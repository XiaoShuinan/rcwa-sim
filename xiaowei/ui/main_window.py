from __future__ import annotations

import csv
import json
import re
import traceback
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any, Literal

import numpy as np
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import QThread, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QFont, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from ..analyzers import (
    BlazedGratingAnalyzer,
    MetasurfacePhaseAnalyzer,
)
from ..layers import BaseOpticalLayer, BinaryGratingLayer, HomogeneousLayer
from ..materials import BUILTIN_MATERIALS
from ..models import MaterialSpec
from ..parallel_sweep import ParallelSweepParams, run_parallel_analysis, run_serial_analysis
from .about_dialog import AboutDialog
from .help_dialog import HelpDialog


PolarizationMode = Literal["TE", "TM", "Unpolarized"]
ChartType = Literal["efficiency", "phase"]
ThemeMode = Literal["light", "dark"]

LDE_HEADERS = [
    "层类型",
    "厚度 / 高度 (um)",
    "材料 A",
    "材料 B",
    "占空比",
    "其他参数",
]
LAYER_TYPE_ITEMS = [
    ("HomogeneousLayer", "homogeneous"),
    ("BinaryGratingLayer", "binary"),
]
CHART_TYPE_ITEMS = [
    ("衍射效率 (Efficiency)", "efficiency"),
    ("复振幅相位 (Phase)", "phase"),
]
POLARIZATION_ITEMS = [
    ("TE", "TE"),
    ("TM", "TM"),
    ("非偏振", "Unpolarized"),
]

COL_LAYER_TYPE = 0
COL_THICKNESS = 1
COL_MATERIAL_A = 2
COL_MATERIAL_B = 3
COL_FILL_FACTOR = 4
COL_PARAMS = 5


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


@dataclass(frozen=True, slots=True)
class GlobalSweepConfig:
    lambda_start: float
    lambda_stop: float
    lambda_points: int
    theta_i_deg: float
    polarization: PolarizationMode
    period_um: float
    harmonics: int
    superstrate: MaterialSpec
    substrate: MaterialSpec
    use_parallel: bool
    max_workers: int

    @property
    def lambda_values(self) -> np.ndarray:
        return np.linspace(self.lambda_start, self.lambda_stop, self.lambda_points)


@dataclass(frozen=True, slots=True)
class AnalyzerConfig:
    target_order: int
    chart_type: ChartType


@dataclass(frozen=True, slots=True)
class SimulationJob:
    global_config: GlobalSweepConfig
    analyzer_config: AnalyzerConfig
    layers: tuple[BaseOpticalLayer, ...]


@dataclass(frozen=True, slots=True)
class PlotTrace:
    label: str
    values: np.ndarray
    color: str
    linestyle: str = "-"
    linewidth: float = 2.0


@dataclass(slots=True)
class AnalysisRunResult:
    lambda_values: np.ndarray
    traces: list[PlotTrace]
    title: str
    x_label: str
    y_label: str
    summary_lines: list[str]
    log_lines: list[str]
    export_headers: list[str]
    export_matrix: np.ndarray
    elapsed_s: float
    chart_type: ChartType


class TaskThread(QThread):
    progress = Signal(str)
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, *args, **kwargs) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs

    def run(self) -> None:
        try:
            result = self.fn(*self.args, progress=self.progress.emit, **self.kwargs)
            self.succeeded.emit(result)
        except Exception:
            self.failed.emit(traceback.format_exc())


class PlotCanvas(FigureCanvasQTAgg):
    def __init__(self, font_family: str, theme_mode: ThemeMode = "light") -> None:
        self.figure = Figure(figsize=(9.4, 6.4), dpi=110, facecolor="white")
        self.ax = self.figure.add_subplot(111)
        self.font_family = font_family
        self.theme_mode = theme_mode
        super().__init__(self.figure)
        self.style_axes()

    def style_axes(self) -> None:
        self.ax.clear()
        if self.theme_mode == "dark":
            face = "#111827"
            text = "#E5E7EB"
            grid_major = 0.22
            grid_minor = 0.10
            self.figure.set_facecolor("#111827")
        else:
            face = "#FFFFFF"
            text = "#182230"
            grid_major = 0.18
            grid_minor = 0.08
            self.figure.set_facecolor("#FFFFFF")
        self.ax.set_facecolor(face)
        self.ax.grid(True, which="major", alpha=grid_major)
        self.ax.grid(True, which="minor", alpha=grid_minor)
        self.ax.minorticks_on()
        self.ax.tick_params(labelsize=11, colors=text, pad=8)
        self.ax.xaxis.label.set_color(text)
        self.ax.yaxis.label.set_color(text)
        self.ax.title.set_color(text)
        for spine in self.ax.spines.values():
            spine.set_color(text)
        for item in (
            self.ax.xaxis.label,
            self.ax.yaxis.label,
            self.ax.title,
            *self.ax.get_xticklabels(),
            *self.ax.get_yticklabels(),
        ):
            item.set_fontfamily(self.font_family)
        self.figure.subplots_adjust(left=0.15, right=0.985, bottom=0.22, top=0.94)


class ResultPlotWindow(QDialog):
    def __init__(self, title: str, font_family: str, theme_mode: ThemeMode, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(False)
        self.resize(1160, 780)
        self.canvas = PlotCanvas(font_family=font_family, theme_mode=theme_mode)
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("plotTitle")

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)
        root.addWidget(self.title_label)
        root.addWidget(self.toolbar)
        root.addWidget(self.canvas, 1)

    def sync_style(self, title: str, font_family: str, theme_mode: ThemeMode) -> None:
        self.setWindowTitle(title)
        self.title_label.setText(title)
        self.canvas.font_family = font_family
        self.canvas.theme_mode = theme_mode
        self.canvas.style_axes()


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.language = "zh"
        self.theme_mode: ThemeMode = "light"
        self.font_family = str(
            QApplication.instance().property("preferred_font_family") if QApplication.instance() else ""
        ) or "Source Han Sans SC"
        self._thread: TaskThread | None = None
        self._plot_window: ResultPlotWindow | None = None
        self._current_result: AnalysisRunResult | None = None
        self._last_elapsed_s: float = 0.0

        icon_path = project_root() / "xiaowei" / "assets" / "xiaowei.ico"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setWindowTitle("晓微（KnowpticsMeta） | RCWA 光学仿真平台")
        self.resize(1620, 980)
        self.setDockOptions(
            QMainWindow.DockOption.AllowNestedDocks
            | QMainWindow.DockOption.AllowTabbedDocks
            | QMainWindow.DockOption.GroupedDragging
        )

        self._build_ui()
        self._build_menu_bar()
        self._build_tool_bar()
        self._apply_style()
        self._apply_defaults()

    def _build_ui(self) -> None:
        self._build_system_explorer_dock()
        self._build_lde_dock()
        self.setCentralWidget(self._build_analysis_result_panel())
        self.setStatusBar(QStatusBar(self))
        self.statusBar().showMessage("就绪")

    def _build_system_explorer_dock(self) -> None:
        self.system_dock = QDockWidget("System Explorer", self)
        self.system_dock.setObjectName("systemDock")
        self.system_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )

        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        scan_group = QGroupBox("扫描与入射条件")
        scan_form = QFormLayout(scan_group)
        scan_form.setSpacing(10)
        self.lambda_start = self._double_spin(0.9, 0.05, 50.0, 4)
        self.lambda_stop = self._double_spin(1.7, 0.05, 50.0, 4)
        self.lambda_points = self._int_spin(101, 2, 5000)
        self.theta_i = self._double_spin(15.0, -89.0, 89.0, 4)
        self.polarization = QComboBox()
        for text, value in POLARIZATION_ITEMS:
            self.polarization.addItem(text, value)
        scan_form.addRow("起始波长 (um)", self.lambda_start)
        scan_form.addRow("终止波长 (um)", self.lambda_stop)
        scan_form.addRow("采样点数", self.lambda_points)
        scan_form.addRow("入射角 Theta_i (deg)", self.theta_i)
        scan_form.addRow("偏振态", self.polarization)

        env_group = QGroupBox("边界条件与求解器")
        env_form = QFormLayout(env_group)
        env_form.setSpacing(10)
        self.period_um = self._double_spin(3.3333, 1.0e-4, 1.0e6, 6)
        self.superstrate_material = self._material_combo("空气 Air")
        self.substrate_material = self._material_combo("BK7 (Sellmeier)")
        self.harmonics = self._int_spin(31, 1, 401)
        self.use_parallel = QCheckBox("启用多进程并行波长扫描")
        self.max_workers = self._int_spin(0, 0, 128)
        self.max_workers.setSpecialValueText("自动")
        self.use_parallel.stateChanged.connect(self._sync_parallel_controls)
        env_form.addRow("全局周期 Period (um)", self.period_um)
        env_form.addRow("入射介质 Superstrate", self.superstrate_material)
        env_form.addRow("基底材料 Substrate", self.substrate_material)
        env_form.addRow("保留谐波数 Harmonics", self.harmonics)
        env_form.addRow("并行求解", self.use_parallel)
        env_form.addRow("最大进程数", self.max_workers)

        env_note = QLabel(
            "材料输入支持三种形式：数据库名称、csv:路径、或 n=1.45,k=0 这种自定义写法。"
        )
        env_note.setWordWrap(True)
        env_note.setObjectName("softNote")

        root.addWidget(scan_group)
        root.addWidget(env_group)
        root.addWidget(env_note)
        root.addStretch(1)

        self.system_dock.setWidget(container)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.system_dock)

    def _build_lde_dock(self) -> None:
        self.lde_dock = QDockWidget("Layer Data Editor (LDE)", self)
        self.lde_dock.setObjectName("ldeDock")
        self.lde_dock.setFeatures(
            QDockWidget.DockWidgetFeature.DockWidgetMovable
            | QDockWidget.DockWidgetFeature.DockWidgetFloatable
        )

        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        button_row = QHBoxLayout()
        self.insert_row_button = QPushButton("添加层 Insert")
        self.delete_row_button = QPushButton("删除层 Delete")
        self.move_up_button = QPushButton("上移 Move Up")
        self.move_down_button = QPushButton("下移 Move Down")
        for button in (
            self.insert_row_button,
            self.delete_row_button,
            self.move_up_button,
            self.move_down_button,
        ):
            button_row.addWidget(button)
        button_row.addStretch(1)

        self.insert_row_button.clicked.connect(self.insert_lde_row)
        self.delete_row_button.clicked.connect(self.delete_lde_row)
        self.move_up_button.clicked.connect(lambda: self.move_lde_row(-1))
        self.move_down_button.clicked.connect(lambda: self.move_lde_row(1))

        self.lde_table = QTableWidget(0, len(LDE_HEADERS))
        self.lde_table.setHorizontalHeaderLabels(LDE_HEADERS)
        self.lde_table.verticalHeader().setVisible(True)
        self.lde_table.setAlternatingRowColors(True)
        self.lde_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.lde_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.lde_table.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.SelectedClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        header = self.lde_table.horizontalHeader()
        header.setSectionResizeMode(COL_LAYER_TYPE, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_THICKNESS, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_MATERIAL_A, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_MATERIAL_B, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(COL_FILL_FACTOR, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(COL_PARAMS, QHeaderView.ResizeMode.Stretch)

        note = QLabel(
            "其他参数列示例：period=3.3333; x_center=0.50。"
            "均匀层会忽略材料 B 与占空比，二元层会读取 Fill Factor 与 x_center。"
        )
        note.setWordWrap(True)
        note.setObjectName("softNote")

        root.addLayout(button_row)
        root.addWidget(self.lde_table, 1)
        root.addWidget(note)

        self.lde_dock.setWidget(container)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.lde_dock)
        self.splitDockWidget(self.system_dock, self.lde_dock, Qt.Orientation.Vertical)

    def _build_analysis_result_panel(self) -> QWidget:
        container = QWidget()
        root = QVBoxLayout(container)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(12)

        analyzer_group = QGroupBox("Analysis & Result")
        analyzer_layout = QGridLayout(analyzer_group)
        analyzer_layout.setContentsMargins(14, 14, 14, 14)
        analyzer_layout.setHorizontalSpacing(12)
        analyzer_layout.setVerticalSpacing(10)

        self.target_order = self._int_spin(-1, -200, 200)
        self.chart_type = QComboBox()
        for text, value in CHART_TYPE_ITEMS:
            self.chart_type.addItem(text, value)
        self.run_button = QPushButton("开始分析")
        self.popout_button = QPushButton("独立图窗")
        self.popout_button.setEnabled(False)

        self.run_button.clicked.connect(self.on_run_clicked)
        self.popout_button.clicked.connect(self.open_plot_window)

        analyzer_layout.addWidget(QLabel("目标级次"), 0, 0)
        analyzer_layout.addWidget(self.target_order, 0, 1)
        analyzer_layout.addWidget(QLabel("图表类型"), 0, 2)
        analyzer_layout.addWidget(self.chart_type, 0, 3)
        analyzer_layout.addWidget(self.run_button, 0, 4)
        analyzer_layout.addWidget(self.popout_button, 0, 5)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)

        plot_card = QFrame()
        plot_card.setObjectName("card")
        plot_layout = QVBoxLayout(plot_card)
        plot_layout.setContentsMargins(16, 16, 16, 16)
        plot_layout.setSpacing(10)
        self.plot_title = QLabel("当前图形将在此显示")
        self.plot_title.setObjectName("plotTitle")
        self.canvas = PlotCanvas(font_family=self.font_family, theme_mode=self.theme_mode)
        self.plot_toolbar = NavigationToolbar2QT(self.canvas, plot_card)
        plot_layout.addWidget(self.plot_title)
        plot_layout.addWidget(self.plot_toolbar)
        plot_layout.addWidget(self.canvas, 1)

        bottom_tabs = QTabWidget()
        self.summary_text = QPlainTextEdit()
        self.summary_text.setReadOnly(True)
        self.log_text = QPlainTextEdit()
        self.log_text.setReadOnly(True)
        bottom_tabs.addTab(self.summary_text, "摘要")
        bottom_tabs.addTab(self.log_text, "日志")

        splitter.addWidget(plot_card)
        splitter.addWidget(bottom_tabs)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([720, 240])

        root.addWidget(analyzer_group)
        root.addWidget(splitter, 1)
        return container

    def _build_menu_bar(self) -> None:
        menu_bar = self.menuBar()
        menu_bar.clear()

        file_menu = menu_bar.addMenu("文件")
        self.action_import_settings = QAction("导入设置...", self)
        self.action_export_settings = QAction("导出设置...", self)
        self.action_export_data = QAction("导出仿真数据...", self)
        self.action_export_plot = QAction("导出当前图像...", self)
        self.action_import_material = QAction("导入材料 CSV...", self)
        self.action_exit = QAction("退出", self)
        file_menu.addAction(self.action_import_settings)
        file_menu.addAction(self.action_export_settings)
        file_menu.addSeparator()
        file_menu.addAction(self.action_export_data)
        file_menu.addAction(self.action_export_plot)
        file_menu.addSeparator()
        file_menu.addAction(self.action_import_material)
        file_menu.addSeparator()
        file_menu.addAction(self.action_exit)

        compute_menu = menu_bar.addMenu("计算")
        self.action_run = QAction("运行分析", self)
        self.action_insert_row = QAction("添加层", self)
        self.action_delete_row = QAction("删除层", self)
        compute_menu.addAction(self.action_run)
        compute_menu.addSeparator()
        compute_menu.addAction(self.action_insert_row)
        compute_menu.addAction(self.action_delete_row)

        extensions_menu = menu_bar.addMenu("扩展")
        self.action_nn_reserved = QAction("神经网络自动设计（预留）", self)
        extensions_menu.addAction(self.action_nn_reserved)

        view_menu = menu_bar.addMenu("视图")
        theme_group = QActionGroup(self)
        self.action_theme_light = QAction("浅色模式", self, checkable=True)
        self.action_theme_dark = QAction("深色模式", self, checkable=True)
        self.action_theme_light.setChecked(True)
        theme_group.addAction(self.action_theme_light)
        theme_group.addAction(self.action_theme_dark)
        view_menu.addAction(self.action_theme_light)
        view_menu.addAction(self.action_theme_dark)

        help_menu = menu_bar.addMenu("帮助")
        self.action_help = QAction("帮助文档...", self)
        self.action_about = QAction("关于本软件...", self)
        help_menu.addAction(self.action_help)
        help_menu.addAction(self.action_about)

        self.action_import_settings.triggered.connect(self.import_settings)
        self.action_export_settings.triggered.connect(self.export_settings)
        self.action_export_data.triggered.connect(self.export_simulation_data)
        self.action_export_plot.triggered.connect(self.export_plot_image)
        self.action_import_material.triggered.connect(self.import_material_csv)
        self.action_exit.triggered.connect(self.close)
        self.action_run.triggered.connect(self.on_run_clicked)
        self.action_insert_row.triggered.connect(self.insert_lde_row)
        self.action_delete_row.triggered.connect(self.delete_lde_row)
        self.action_nn_reserved.triggered.connect(self.show_extension_placeholder)
        self.action_theme_light.triggered.connect(lambda: self.set_theme("light"))
        self.action_theme_dark.triggered.connect(lambda: self.set_theme("dark"))
        self.action_help.triggered.connect(self.show_help_dialog)
        self.action_about.triggered.connect(self.show_about_dialog)

    def _build_tool_bar(self) -> None:
        toolbar = QToolBar("Main", self)
        toolbar.setMovable(False)
        toolbar.addAction(self.action_run)
        toolbar.addSeparator()
        toolbar.addAction(self.action_insert_row)
        toolbar.addAction(self.action_delete_row)
        toolbar.addSeparator()
        toolbar.addAction(self.action_export_plot)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, toolbar)

    def _apply_style(self) -> None:
        app = QApplication.instance()
        if app is not None:
            app.setFont(QFont(self.font_family, 10))

        if self.theme_mode == "dark":
            stylesheet = """
            QWidget { background: #0F172A; color: #E5E7EB; font-family: "__FONT__"; }
            QFrame#card, QGroupBox, QDockWidget::title {
                background: #111827; border-radius: 16px; border: 1px solid #334155;
            }
            QGroupBox {
                margin-top: 10px; padding-top: 12px; font-weight: 700;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; }
            QLabel#plotTitle { font-size: 16px; font-weight: 700; color: #93C5FD; }
            QLabel#softNote { color: #94A3B8; }
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTableWidget, QTabWidget::pane {
                background: #0B1220; border: 1px solid #334155; border-radius: 10px; padding: 6px 8px;
            }
            QPushButton {
                background: #1D4ED8; color: #EFF6FF; border: none; border-radius: 12px;
                padding: 8px 14px; font-weight: 700;
            }
            QPushButton:hover { background: #2563EB; }
            QPushButton:disabled { background: #1E293B; color: #64748B; }
            QTableWidget { gridline-color: #334155; alternate-background-color: #111827; }
            QHeaderView::section { background: #111827; color: #E5E7EB; border: 1px solid #334155; padding: 6px; }
            QMenuBar, QMenu, QToolBar, QStatusBar { background: #0F172A; color: #E5E7EB; }
            """
        else:
            stylesheet = """
            QWidget { background: #F5F7FB; color: #182230; font-family: "__FONT__"; }
            QFrame#card, QGroupBox, QDockWidget::title {
                background: #FFFFFF; border-radius: 16px; border: 1px solid #E5EAF2;
            }
            QGroupBox {
                margin-top: 10px; padding-top: 12px; font-weight: 700;
            }
            QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 4px; }
            QLabel#plotTitle { font-size: 16px; font-weight: 700; color: #3557D4; }
            QLabel#softNote { color: #667085; }
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTableWidget, QTabWidget::pane {
                background: #FBFDFF; border: 1px solid #D7E0EE; border-radius: 10px; padding: 6px 8px;
            }
            QPushButton {
                background: #EAF0FF; color: #3557D4; border: none; border-radius: 12px;
                padding: 8px 14px; font-weight: 700;
            }
            QPushButton:hover { background: #DCE7FF; }
            QPushButton:disabled { background: #F2F4F7; color: #98A2B3; }
            QTableWidget { gridline-color: #D7E0EE; alternate-background-color: #F8FAFC; }
            QHeaderView::section { background: #F8FAFC; color: #182230; border: 1px solid #D7E0EE; padding: 6px; }
            QMenuBar, QMenu, QToolBar, QStatusBar { background: #FFFFFF; color: #182230; }
            """
        self.setStyleSheet(stylesheet.replace("__FONT__", self.font_family))
        if hasattr(self, "canvas"):
            self.canvas.theme_mode = self.theme_mode
            self.canvas.font_family = self.font_family
            self.canvas.style_axes()
        if self._plot_window is not None:
            self._plot_window.sync_style(self.plot_title.text(), self.font_family, self.theme_mode)

    def _apply_defaults(self) -> None:
        self.lambda_start.setValue(0.9)
        self.lambda_stop.setValue(1.7)
        self.lambda_points.setValue(101)
        self.theta_i.setValue(15.0)
        self.period_um.setValue(3.333333)
        self.harmonics.setValue(31)
        self.use_parallel.setChecked(True)
        self.max_workers.setValue(0)
        self.superstrate_material.setCurrentText("空气 Air")
        self.substrate_material.setCurrentText("BK7 (Sellmeier)")
        self.target_order.setValue(-1)
        self.chart_type.setCurrentIndex(0)
        self.summary_text.setPlainText(
            "System Explorer 负责全局环境参数，Layer Data Editor 逐层定义结构。\n"
            "点击“开始分析”后，程序会遍历 LDE，将每一行转换为 BaseOpticalLayer，"
            "然后直接调用 parallel_sweep + Analyzer 完成波长扫描。"
        )
        self.log_text.setPlainText("界面已切换为 Layer Data Editor 模式。")
        self.lde_table.setRowCount(0)
        self.insert_lde_row()
        self._sync_parallel_controls()
        self._current_result = None
        self._last_elapsed_s = 0.0
        self.popout_button.setEnabled(False)

    def _double_spin(
        self,
        value: float,
        min_value: float,
        max_value: float,
        decimals: int,
        step: float = 0.1,
    ) -> QDoubleSpinBox:
        widget = QDoubleSpinBox()
        widget.setRange(min_value, max_value)
        widget.setDecimals(decimals)
        widget.setSingleStep(step)
        widget.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        widget.setValue(value)
        return widget

    def _int_spin(self, value: int, min_value: int, max_value: int, step: int = 1) -> QSpinBox:
        widget = QSpinBox()
        widget.setRange(min_value, max_value)
        widget.setSingleStep(step)
        widget.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        widget.setValue(value)
        return widget

    def _material_combo(self, initial_text: str) -> QComboBox:
        combo = QComboBox()
        combo.setEditable(True)
        for name in BUILTIN_MATERIALS:
            combo.addItem(name)
        combo.setCurrentText(initial_text)
        combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        return combo

    def _default_row_state(self, layer_type: str = "binary") -> dict[str, str]:
        return {
            "layer_type": layer_type,
            "thickness": "0.10",
            "material_a": "铝 Al (Rakic 1998)",
            "material_b": "空气 Air",
            "fill_factor": "0.50",
            "params": "x_center=0.50",
        }

    def insert_lde_row(self) -> None:
        row = self.lde_table.currentRow()
        insert_row = self.lde_table.rowCount() if row < 0 else row + 1
        self.lde_table.insertRow(insert_row)
        self._apply_row_state(insert_row, self._default_row_state())
        self.lde_table.selectRow(insert_row)

    def delete_lde_row(self) -> None:
        row = self.lde_table.currentRow()
        if row < 0 and self.lde_table.rowCount():
            row = self.lde_table.rowCount() - 1
        if row >= 0:
            self.lde_table.removeRow(row)
        if self.lde_table.rowCount() == 0:
            self.insert_lde_row()

    def move_lde_row(self, direction: int) -> None:
        row = self.lde_table.currentRow()
        if row < 0:
            return
        target = row + direction
        if target < 0 or target >= self.lde_table.rowCount():
            return
        current_state = self._capture_row_state(row)
        target_state = self._capture_row_state(target)
        self._apply_row_state(row, target_state)
        self._apply_row_state(target, current_state)
        self.lde_table.selectRow(target)

    def _capture_row_state(self, row: int) -> dict[str, str]:
        return {
            "layer_type": self._layer_type_combo(row).currentData(),
            "thickness": self._item_text(row, COL_THICKNESS),
            "material_a": self._material_combo_widget(row, COL_MATERIAL_A).currentText().strip(),
            "material_b": self._material_combo_widget(row, COL_MATERIAL_B).currentText().strip(),
            "fill_factor": self._item_text(row, COL_FILL_FACTOR),
            "params": self._item_text(row, COL_PARAMS),
        }

    def _apply_row_state(self, row: int, state: dict[str, str]) -> None:
        layer_combo = self._ensure_layer_type_combo(row)
        material_a = self._ensure_material_combo(row, COL_MATERIAL_A)
        material_b = self._ensure_material_combo(row, COL_MATERIAL_B)

        index = max(0, layer_combo.findData(state.get("layer_type", "binary")))
        layer_combo.setCurrentIndex(index)
        material_a.setCurrentText(state.get("material_a", "空气 Air"))
        material_b.setCurrentText(state.get("material_b", "空气 Air"))

        for col, value in (
            (COL_THICKNESS, state.get("thickness", "0.10")),
            (COL_FILL_FACTOR, state.get("fill_factor", "0.50")),
            (COL_PARAMS, state.get("params", "")),
        ):
            item = self.lde_table.item(row, col)
            if item is None:
                item = QTableWidgetItem()
                self.lde_table.setItem(row, col, item)
            item.setText(value)
        self._sync_lde_row(row)

    def _ensure_layer_type_combo(self, row: int) -> QComboBox:
        combo = self.lde_table.cellWidget(row, COL_LAYER_TYPE)
        if isinstance(combo, QComboBox):
            return combo
        combo = QComboBox()
        for text, value in LAYER_TYPE_ITEMS:
            combo.addItem(text, value)
        combo.currentIndexChanged.connect(lambda: self._sync_lde_row_by_widget(combo))
        self.lde_table.setCellWidget(row, COL_LAYER_TYPE, combo)
        return combo

    def _ensure_material_combo(self, row: int, column: int) -> QComboBox:
        combo = self.lde_table.cellWidget(row, column)
        if isinstance(combo, QComboBox):
            return combo
        combo = self._material_combo("空气 Air")
        self.lde_table.setCellWidget(row, column, combo)
        return combo

    def _layer_type_combo(self, row: int) -> QComboBox:
        combo = self.lde_table.cellWidget(row, COL_LAYER_TYPE)
        if not isinstance(combo, QComboBox):
            raise ValueError(f"第 {row + 1} 行缺少层类型控件。")
        return combo

    def _material_combo_widget(self, row: int, column: int) -> QComboBox:
        combo = self.lde_table.cellWidget(row, column)
        if not isinstance(combo, QComboBox):
            raise ValueError(f"第 {row + 1} 行的材料控件不完整。")
        return combo

    def _item_text(self, row: int, column: int) -> str:
        item = self.lde_table.item(row, column)
        return item.text().strip() if item is not None else ""

    def _sync_lde_row_by_widget(self, combo: QComboBox) -> None:
        for row in range(self.lde_table.rowCount()):
            if self.lde_table.cellWidget(row, COL_LAYER_TYPE) is combo:
                self._sync_lde_row(row)
                return

    def _sync_lde_row(self, row: int) -> None:
        layer_type = self._layer_type_combo(row).currentData()
        material_b = self._material_combo_widget(row, COL_MATERIAL_B)
        fill_item = self.lde_table.item(row, COL_FILL_FACTOR)
        params_item = self.lde_table.item(row, COL_PARAMS)
        if fill_item is None:
            fill_item = QTableWidgetItem("0.50")
            self.lde_table.setItem(row, COL_FILL_FACTOR, fill_item)
        if params_item is None:
            params_item = QTableWidgetItem("")
            self.lde_table.setItem(row, COL_PARAMS, params_item)

        is_binary = layer_type == "binary"
        material_b.setEnabled(is_binary)
        params_item.setFlags(
            Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | (Qt.ItemFlag.ItemIsEditable if is_binary else Qt.ItemFlag.NoItemFlags)
        )
        if not is_binary:
            fill_item.setFlags(Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
            fill_item.setText("1.00")
            params_item.setText("")
            material_b.setCurrentText("空气 Air")
        else:
            fill_item.setFlags(
                Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsEditable
            )
            params_item.setFlags(
                Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsEditable
            )

    def _sync_parallel_controls(self) -> None:
        self.max_workers.setEnabled(self.use_parallel.isChecked())

    def _collect_global_config(self) -> GlobalSweepConfig:
        lambda_start = self.lambda_start.value()
        lambda_stop = self.lambda_stop.value()
        if lambda_stop <= lambda_start:
            raise ValueError("终止波长必须大于起始波长。")
        return GlobalSweepConfig(
            lambda_start=lambda_start,
            lambda_stop=lambda_stop,
            lambda_points=self.lambda_points.value(),
            theta_i_deg=self.theta_i.value(),
            polarization=self.polarization.currentData(),
            period_um=self.period_um.value(),
            harmonics=self.harmonics.value(),
            superstrate=parse_material_text(self.superstrate_material.currentText()),
            substrate=parse_material_text(self.substrate_material.currentText()),
            use_parallel=self.use_parallel.isChecked(),
            max_workers=self.max_workers.value(),
        )

    def _collect_analyzer_config(self) -> AnalyzerConfig:
        return AnalyzerConfig(
            target_order=self.target_order.value(),
            chart_type=self.chart_type.currentData(),
        )

    def _parse_lde_to_layers(self) -> list[BaseOpticalLayer]:
        period = self.period_um.value()
        if self.lde_table.rowCount() == 0:
            raise ValueError("Layer Data Editor 不能为空。")

        layers: list[BaseOpticalLayer] = []
        for row in range(self.lde_table.rowCount()):
            row_index = row + 1
            layer_type = self._layer_type_combo(row).currentData()
            thickness = parse_float_text(self._item_text(row, COL_THICKNESS), f"LDE 第 {row_index} 行厚度")
            material_a = parse_material_text(self._material_combo_widget(row, COL_MATERIAL_A).currentText())
            params = parse_params_text(self._item_text(row, COL_PARAMS))
            layer_period = float(params.get("period", period))
            if not np.isclose(layer_period, period):
                raise ValueError(
                    f"LDE 第 {row_index} 行周期 {layer_period:.6f} um 与全局周期 {period:.6f} um 不一致。"
                )

            if layer_type == "homogeneous":
                layers.append(
                    HomogeneousLayer(
                        period=layer_period,
                        thickness=thickness,
                        material=material_a,
                    )
                )
                continue

            if layer_type == "binary":
                material_b = parse_material_text(self._material_combo_widget(row, COL_MATERIAL_B).currentText())
                fill_factor = parse_float_text(self._item_text(row, COL_FILL_FACTOR), f"LDE 第 {row_index} 行占空比")
                x_center = float(params.get("x_center", params.get("center", 0.5)))
                layers.append(
                    BinaryGratingLayer(
                        period=layer_period,
                        thickness=thickness,
                        fill_factor=fill_factor,
                        material_a=material_a,
                        material_b=material_b,
                        x_center_fraction=x_center,
                    )
                )
                continue

            raise ValueError(f"暂不支持的层类型：{layer_type}")
        return layers

    def on_run_clicked(self) -> None:
        try:
            global_config = self._collect_global_config()
            analyzer_config = self._collect_analyzer_config()
            layers = tuple(self._parse_lde_to_layers())
        except Exception as exc:
            self._show_error("输入错误", str(exc))
            return

        job = SimulationJob(
            global_config=global_config,
            analyzer_config=analyzer_config,
            layers=layers,
        )
        self._start_thread(run_lde_simulation, self._on_simulation_finished, job)

    def _start_thread(self, fn, on_success, *args) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._show_error("任务占用中", "当前已有一个计算任务正在运行，请等待其结束。")
            return
        self.run_button.setEnabled(False)
        self.statusBar().showMessage("正在计算...")
        self.log_text.appendPlainText("开始执行分析任务。")
        self._thread = TaskThread(fn, *args)
        self._thread.progress.connect(self._append_log)
        self._thread.failed.connect(self._on_task_failed)
        self._thread.succeeded.connect(on_success)
        self._thread.finished.connect(self._on_task_complete)
        self._thread.start()

    def _on_task_complete(self) -> None:
        self.run_button.setEnabled(True)

    def _on_task_failed(self, traceback_text: str) -> None:
        self.log_text.appendPlainText(traceback_text)
        message = traceback_text.splitlines()[-1] if traceback_text.strip() else "Unknown error"
        self.statusBar().showMessage("计算失败")
        self._show_error("计算错误", message)

    def _on_simulation_finished(self, result: AnalysisRunResult) -> None:
        self._current_result = result
        self._last_elapsed_s = result.elapsed_s
        self.plot_run_result(result)
        self.summary_text.setPlainText("\n".join(result.summary_lines))
        for line in result.log_lines:
            self.log_text.appendPlainText(line)
        self.log_text.appendPlainText(f"计算时长：{result.elapsed_s:.3f} s")
        self.statusBar().showMessage(f"计算完成，用时 {result.elapsed_s:.3f} s")
        self.popout_button.setEnabled(True)

    def plot_run_result(
        self,
        result: AnalysisRunResult,
        canvas: PlotCanvas | None = None,
        sync_popout: bool = True,
    ) -> None:
        target_canvas = canvas or self.canvas
        target_canvas.style_axes()
        ax = target_canvas.ax
        for trace in result.traces:
            ax.plot(
                result.lambda_values,
                trace.values,
                linestyle=trace.linestyle,
                linewidth=trace.linewidth,
                color=trace.color,
                label=trace.label,
            )
        ax.set_title(result.title)
        ax.set_xlabel(result.x_label, labelpad=12)
        ax.set_ylabel(result.y_label, labelpad=14)
        for item in (
            ax.xaxis.label,
            ax.yaxis.label,
            ax.title,
            *ax.get_xticklabels(),
            *ax.get_yticklabels(),
        ):
            item.set_fontfamily(self.font_family)
        x_min, x_max = float(result.lambda_values[0]), float(result.lambda_values[-1])
        all_y = np.concatenate([np.ravel(trace.values) for trace in result.traces]) if result.traces else np.array([0.0, 1.0])
        y_min = float(np.nanmin(all_y))
        y_max = float(np.nanmax(all_y))
        span = max(1.0e-6, y_max - y_min)
        lower = y_min - 0.10 * span
        upper = y_max + 0.10 * span
        if result.chart_type == "efficiency":
            lower = max(0.0, lower)
            upper = min(100.0, upper)
        ax.set_xlim(x_min, x_max)
        ax.set_ylim(lower, upper if upper > lower else lower + 1.0)
        legend = ax.legend(loc="best", frameon=False)
        if legend is not None:
            for text in legend.get_texts():
                text.set_fontfamily(self.font_family)
        target_canvas.figure.subplots_adjust(left=0.15, right=0.985, bottom=0.22, top=0.94)
        target_canvas.draw_idle()
        if canvas is None:
            self.plot_title.setText(result.title)
            if sync_popout and self._plot_window is not None and self._plot_window.isVisible():
                self.plot_run_result(result, canvas=self._plot_window.canvas, sync_popout=False)

    def open_plot_window(self) -> None:
        if self._current_result is None:
            QMessageBox.information(self, "结果图形", "当前没有可显示的图形结果。")
            return
        if self._plot_window is None:
            self._plot_window = ResultPlotWindow(self.plot_title.text(), self.font_family, self.theme_mode, self)
        self._plot_window.sync_style(self.plot_title.text(), self.font_family, self.theme_mode)
        self.plot_run_result(self._current_result, canvas=self._plot_window.canvas, sync_popout=False)
        self._plot_window.show()
        self._plot_window.raise_()
        self._plot_window.activateWindow()

    def import_settings(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "导入设置",
            str(project_root()),
            "JSON Files (*.json)",
        )
        if not file_path:
            return
        payload = json.loads(Path(file_path).read_text(encoding="utf-8"))
        self.lambda_start.setValue(float(payload["system"]["lambda_start"]))
        self.lambda_stop.setValue(float(payload["system"]["lambda_stop"]))
        self.lambda_points.setValue(int(payload["system"]["lambda_points"]))
        self.theta_i.setValue(float(payload["system"]["theta_i_deg"]))
        self.period_um.setValue(float(payload["system"]["period_um"]))
        self.harmonics.setValue(int(payload["system"]["harmonics"]))
        self._set_combo_data(self.polarization, payload["system"]["polarization"])
        self.superstrate_material.setCurrentText(payload["system"]["superstrate"])
        self.substrate_material.setCurrentText(payload["system"]["substrate"])
        self.use_parallel.setChecked(bool(payload["system"]["use_parallel"]))
        self.max_workers.setValue(int(payload["system"]["max_workers"]))
        self.target_order.setValue(int(payload["analysis"]["target_order"]))
        self._set_combo_data(self.chart_type, payload["analysis"]["chart_type"])

        self.lde_table.setRowCount(0)
        for row_state in payload.get("layers", []):
            row = self.lde_table.rowCount()
            self.lde_table.insertRow(row)
            self._apply_row_state(row, row_state)
        if self.lde_table.rowCount() == 0:
            self.insert_lde_row()
        self._sync_parallel_controls()
        self.statusBar().showMessage(f"已导入设置：{file_path}")

    def export_settings(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出设置",
            str(project_root() / "lde_simulation_settings.json"),
            "JSON Files (*.json)",
        )
        if not file_path:
            return
        payload = {
            "system": {
                "lambda_start": self.lambda_start.value(),
                "lambda_stop": self.lambda_stop.value(),
                "lambda_points": self.lambda_points.value(),
                "theta_i_deg": self.theta_i.value(),
                "period_um": self.period_um.value(),
                "harmonics": self.harmonics.value(),
                "polarization": self.polarization.currentData(),
                "superstrate": self.superstrate_material.currentText().strip(),
                "substrate": self.substrate_material.currentText().strip(),
                "use_parallel": self.use_parallel.isChecked(),
                "max_workers": self.max_workers.value(),
            },
            "analysis": {
                "target_order": self.target_order.value(),
                "chart_type": self.chart_type.currentData(),
            },
            "layers": [self._capture_row_state(row) for row in range(self.lde_table.rowCount())],
        }
        Path(file_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self.statusBar().showMessage(f"已导出设置：{file_path}")

    def export_simulation_data(self) -> None:
        if self._current_result is None:
            QMessageBox.information(self, "导出数据", "当前没有可导出的仿真结果。")
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出仿真数据",
            str(project_root() / "analysis_result.csv"),
            "CSV Files (*.csv)",
        )
        if not file_path:
            return
        with open(file_path, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(self._current_result.export_headers)
            writer.writerows(self._current_result.export_matrix.tolist())
        self.statusBar().showMessage(f"已导出数据：{file_path}")

    def export_plot_image(self) -> None:
        if self._current_result is None:
            QMessageBox.information(self, "导出图像", "当前没有可导出的图形结果。")
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出当前图像",
            str(project_root() / "analysis_plot.png"),
            "PNG Files (*.png);;SVG Files (*.svg)",
        )
        if not file_path:
            return
        self.canvas.figure.savefig(file_path, dpi=220, bbox_inches="tight")
        self.statusBar().showMessage(f"已导出图像：{file_path}")

    def import_material_csv(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "导入材料 CSV",
            str(project_root()),
            "CSV Files (*.csv)",
        )
        if not file_path:
            return
        csv_token = f"csv:{file_path}"
        row = self.lde_table.currentRow()
        column = self.lde_table.currentColumn()
        if row >= 0 and column in (COL_MATERIAL_A, COL_MATERIAL_B):
            self._material_combo_widget(row, column).setCurrentText(csv_token)
        else:
            self.superstrate_material.setCurrentText(csv_token)
        self.statusBar().showMessage(f"已加载材料路径：{file_path}")

    def show_extension_placeholder(self) -> None:
        QMessageBox.information(
            self,
            "扩展",
            "这里预留神经网络自动设计、智能参数反演与自动优化接口。",
        )

    def show_help_dialog(self) -> None:
        dialog = HelpDialog("zh", self.theme_mode == "dark", self)
        dialog.exec()

    def show_about_dialog(self) -> None:
        dialog = AboutDialog("zh", self.theme_mode == "dark", self)
        dialog.exec()

    def set_theme(self, theme_mode: ThemeMode) -> None:
        if self.theme_mode == theme_mode:
            return
        self.theme_mode = theme_mode
        self._apply_style()

    def _set_combo_data(self, combo: QComboBox, value: object) -> None:
        for index in range(combo.count()):
            if combo.itemData(index) == value:
                combo.setCurrentIndex(index)
                return

    def _append_log(self, message: str) -> None:
        self.log_text.appendPlainText(message)

    def _show_error(self, title: str, message: str) -> None:
        QMessageBox.critical(self, title, message)


def parse_material_text(raw_text: str) -> MaterialSpec:
    text = raw_text.strip()
    if not text:
        return MaterialSpec(mode="builtin", builtin_name="空气 Air")

    if text.lower().startswith("csv:"):
        csv_path = text[4:].strip()
        if not csv_path:
            raise ValueError("CSV 材料路径不能为空。")
        return MaterialSpec(mode="csv", csv_path=csv_path)

    nk_match = re.match(
        r"^(?:nk:)?\s*n\s*=?\s*([-+0-9.eE]+)\s*[,; ]+\s*k\s*=?\s*([-+0-9.eE]+)\s*$",
        text,
        flags=re.IGNORECASE,
    )
    if nk_match:
        return MaterialSpec(
            mode="custom",
            n_value=float(nk_match.group(1)),
            k_value=float(nk_match.group(2)),
        )

    try:
        return MaterialSpec(mode="custom", n_value=float(text), k_value=0.0)
    except ValueError:
        pass

    lower = text.lower()
    for name in BUILTIN_MATERIALS:
        name_lower = name.lower()
        if lower == name_lower or lower in name_lower or name_lower in lower:
            return MaterialSpec(mode="builtin", builtin_name=name)

    raise ValueError(
        f"无法解析材料输入：{text}\n"
        "请使用数据库名称、csv:路径，或 n=1.45,k=0 这种写法。"
    )


def parse_float_text(raw_text: str, label: str) -> float:
    text = raw_text.strip()
    if not text:
        raise ValueError(f"{label}不能为空。")
    try:
        return float(text)
    except ValueError as exc:
        raise ValueError(f"{label}不是合法数字：{text}") from exc


def parse_params_text(raw_text: str) -> dict[str, float]:
    params: dict[str, float] = {}
    for chunk in re.split(r"[;\n]+", raw_text.strip()):
        item = chunk.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"无法解析参数项：{item}。请使用 key=value 格式。")
        key, value = item.split("=", 1)
        params[key.strip().lower()] = float(value.strip())
    return params


def run_lde_simulation(
    job: SimulationJob,
    progress=None,
) -> AnalysisRunResult:
    start_time = perf_counter()
    lambda_values = job.global_config.lambda_values
    if lambda_values.size < 2:
        raise ValueError("采样点数至少需要为 2。")
    if not job.layers:
        raise ValueError("至少需要一层结构。")

    if progress:
        progress(
            f"已解析 {len(job.layers)} 层，图表类型 = {job.analyzer_config.chart_type}，"
            f"波长点数 = {lambda_values.size}。"
        )

    if job.analyzer_config.chart_type == "efficiency":
        result = run_efficiency_job(job, progress=progress)
    elif job.analyzer_config.chart_type == "phase":
        result = run_phase_job(job, progress=progress)
    else:
        raise ValueError(f"不支持的图表类型：{job.analyzer_config.chart_type}")

    result.elapsed_s = perf_counter() - start_time
    result.summary_lines.insert(0, f"计算时长：{result.elapsed_s:.3f} s")
    result.log_lines.append(f"总耗时：{result.elapsed_s:.3f} s")
    return result


def run_efficiency_job(job: SimulationJob, progress=None) -> AnalysisRunResult:
    lambda_values = job.global_config.lambda_values
    target_order = job.analyzer_config.target_order
    traces: list[PlotTrace] = []
    export_headers = ["lambda_um"]
    export_columns = [lambda_values]
    log_lines: list[str] = []

    if job.global_config.polarization == "Unpolarized":
        te = execute_analyzer_sweep(job, "TE", BlazedGratingAnalyzer(target_order=target_order), progress)
        tm = execute_analyzer_sweep(job, "TM", BlazedGratingAnalyzer(target_order=target_order), progress)
        te_eta = np.asarray([item.target_efficiency for item in te], dtype=float)
        tm_eta = np.asarray([item.target_efficiency for item in tm], dtype=float)
        avg_eta = 0.5 * (te_eta + tm_eta)
        total_r = 0.5 * (
            np.asarray([item.total_reflectance for item in te], dtype=float)
            + np.asarray([item.total_reflectance for item in tm], dtype=float)
        )
        total_t = 0.5 * (
            np.asarray([item.total_transmittance for item in te], dtype=float)
            + np.asarray([item.total_transmittance for item in tm], dtype=float)
        )
        total_loss = 0.5 * (
            np.asarray([item.absorption_loss for item in te], dtype=float)
            + np.asarray([item.absorption_loss for item in tm], dtype=float)
        )

        traces.extend(
            [
                PlotTrace("TE", 100.0 * te_eta, "#0EA5E9", "--", 1.6),
                PlotTrace("TM", 100.0 * tm_eta, "#F97316", "-.", 1.6),
                PlotTrace("平均", 100.0 * avg_eta, "#1D4ED8", "-", 2.6),
            ]
        )
        export_headers.extend(["eta_te_percent", "eta_tm_percent", "eta_avg_percent", "R_percent", "T_percent", "Loss_percent"])
        export_columns.extend([100.0 * te_eta, 100.0 * tm_eta, 100.0 * avg_eta, 100.0 * total_r, 100.0 * total_t, 100.0 * total_loss])
        main_curve = avg_eta
        center_r = total_r
        center_t = total_t
        center_loss = total_loss
        log_lines.append("已完成 TE / TM 双偏振求解，并进行非偏振平均。")
    else:
        polarization = job.global_config.polarization
        analyses = execute_analyzer_sweep(
            job,
            polarization,
            BlazedGratingAnalyzer(target_order=target_order),
            progress,
        )
        main_curve = np.asarray([item.target_efficiency for item in analyses], dtype=float)
        center_r = np.asarray([item.total_reflectance for item in analyses], dtype=float)
        center_t = np.asarray([item.total_transmittance for item in analyses], dtype=float)
        center_loss = np.asarray([item.absorption_loss for item in analyses], dtype=float)
        traces.append(PlotTrace(str(polarization), 100.0 * main_curve, "#1D4ED8", "-", 2.6))
        export_headers.extend(["eta_percent", "R_percent", "T_percent", "Loss_percent"])
        export_columns.extend([100.0 * main_curve, 100.0 * center_r, 100.0 * center_t, 100.0 * center_loss])
        log_lines.append(f"已完成 {polarization} 偏振求解。")

    peak_index = int(np.argmax(main_curve))
    center_index = int(lambda_values.size // 2)
    summary_lines = [
        f"分析器：目标级次 m = {target_order}",
        f"层数：{len(job.layers)}",
        f"全局周期：{job.global_config.period_um:.6f} um",
        f"偏振：{job.global_config.polarization}",
        f"峰值衍射效率：{100.0 * main_curve[peak_index]:.3f} % @ {lambda_values[peak_index]:.4f} um",
        (
            f"中间采样点能量平衡：R = {100.0 * center_r[center_index]:.3f} %, "
            f"T = {100.0 * center_t[center_index]:.3f} %, "
            f"Loss = {100.0 * center_loss[center_index]:.3f} %"
        ),
    ]
    export_matrix = np.column_stack(export_columns)
    return AnalysisRunResult(
        lambda_values=lambda_values,
        traces=traces,
        title=f"目标级次 m = {target_order} 的衍射效率曲线",
        x_label="波长 (um)",
        y_label="反射衍射效率 (%)",
        summary_lines=summary_lines,
        log_lines=log_lines,
        export_headers=export_headers,
        export_matrix=export_matrix,
        elapsed_s=0.0,
        chart_type="efficiency",
    )


def run_phase_job(job: SimulationJob, progress=None) -> AnalysisRunResult:
    if job.global_config.polarization == "Unpolarized":
        raise ValueError("相位分析当前仅支持 TE 或 TM，暂不支持非偏振平均。")
    target_order = job.analyzer_config.target_order
    analyses = execute_analyzer_sweep(
        job,
        job.global_config.polarization,
        MetasurfacePhaseAnalyzer(target_order=target_order),
        progress,
    )
    lambda_values = job.global_config.lambda_values
    phase_values = np.unwrap(np.asarray([item.phase_rad for item in analyses], dtype=float))
    amplitude_values = np.asarray([abs(item.complex_amplitude) for item in analyses], dtype=float)
    amplitude_complex = np.asarray([item.complex_amplitude for item in analyses], dtype=np.complex128)
    export_matrix = np.column_stack(
        [
            lambda_values,
            phase_values,
            amplitude_values,
            np.real(amplitude_complex),
            np.imag(amplitude_complex),
        ]
    )
    summary_lines = [
        f"分析器：S21 m = {target_order} 复振幅相位",
        f"层数：{len(job.layers)}",
        f"偏振：{job.global_config.polarization}",
        f"相位范围：{np.min(phase_values):.4f} rad 到 {np.max(phase_values):.4f} rad",
        f"平均振幅模值：{np.mean(amplitude_values):.6f}",
    ]
    return AnalysisRunResult(
        lambda_values=lambda_values,
        traces=[PlotTrace("Phase", phase_values, "#7C3AED", "-", 2.4)],
        title=f"S21 m = {target_order} 的相位曲线",
        x_label="波长 (um)",
        y_label="相位 (rad)",
        summary_lines=summary_lines,
        log_lines=[f"已完成 {job.global_config.polarization} 偏振相位分析。"],
        export_headers=["lambda_um", "phase_rad", "amplitude_abs", "amplitude_real", "amplitude_imag"],
        export_matrix=export_matrix,
        elapsed_s=0.0,
        chart_type="phase",
    )


def execute_analyzer_sweep(
    job: SimulationJob,
    polarization: Literal["TE", "TM"],
    analyzer,
    progress=None,
) -> list[Any]:
    mode_text = "并行" if job.global_config.use_parallel and job.global_config.lambda_values.size > 1 else "串行"
    if progress:
        progress(
            f"正在执行 {polarization} 偏振 {mode_text} 扫描："
            f"{job.global_config.lambda_values.size} 个波长点。"
        )
    params = ParallelSweepParams(
        theta_i=float(np.deg2rad(job.global_config.theta_i_deg)),
        layers=job.layers,
        n_superstrate=job.global_config.superstrate,
        n_substrate=job.global_config.substrate,
        harmonics=job.global_config.harmonics,
        polarization=polarization,
        analyzer=analyzer,
    )
    max_workers = None if job.global_config.max_workers == 0 else job.global_config.max_workers
    if job.global_config.use_parallel and job.global_config.lambda_values.size > 1:
        analyses, _ = run_parallel_analysis(params, job.global_config.lambda_values, max_workers=max_workers)
    else:
        analyses, _ = run_serial_analysis(params, job.global_config.lambda_values)
    return analyses
