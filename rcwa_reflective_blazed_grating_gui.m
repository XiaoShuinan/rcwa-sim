function rcwa_reflective_blazed_grating_gui()
%RCWA_REFLECTIVE_BLAZED_GRATING_GUI
% Chinese GUI for RCWA simulation of reflective blazed gratings.
%
% Features:
% 1. Staircase RCWA with Redheffer star-product S-matrix cascading
% 2. Li inverse-rule treatment for TM polarization
% 3. Material selection by database / local CSV / custom n,k
% 4. Conformal coating with user-defined normal thickness on a substrate
% 5. Optional comparison against imported reference efficiency data

defaults = defaultParameters();
app = buildApp(defaults);
app.fig.UserData = struct( ...
    'defaults', defaults, ...
    'lastResult', [], ...
    'lastConvergence', [], ...
    'app', app);

setStatus(app, { ...
    '界面已就绪。', ...
    '当前模型为：空气 / 阶梯闪耀结构 / 均匀镀层 / 半无限基底。', ...
    '如果镀层厚度为 0，则退化为无均匀底层镀层模型。'});
updateSummary(app, defaults, []);
syncAllMaterialControls(app);
syncReferenceControls(app);
end

function defaults = defaultParameters()
defaults = struct();

defaults.lambda_start = 0.90;
defaults.lambda_stop = 1.70;
defaults.lambda_points = 121;
defaults.theta_i_deg = 15.0;

defaults.lambda_c = 1.55;
defaults.line_density = 300.0;
defaults.grating_period = 1000 / defaults.line_density;
defaults.blaze_order = -1;

defaults.material_mode = '本地CSV材料';
defaults.material_name = '铝 Al (Rakic 1998)';
defaults.material_file = defaultWorkspaceMaterialFile('Al (Aluminium) - Palik.csv');
defaults.n_real = 1.44;
defaults.k_imag = 16.0;

defaults.coating_thickness = 0.10;

defaults.substrate_mode = '数据库材料';
defaults.substrate_name = 'BK7 (Sellmeier)';
defaults.substrate_file = defaultWorkspaceSubstrateFile();
defaults.substrate_n_real = 1.50;
defaults.substrate_k_imag = 0.0;

defaults.n_superstrate = 1.0;
defaults.n_layers = 60;
defaults.n_harmonics = 51;
defaults.polarization = '非偏振';

defaults.conv_layers = '60, 80, 100';
defaults.conv_harmonics = '51, 75, 101';
defaults.geometry_samples = 2048;
defaults.reference_file = defaultReferenceFileSelection();
end

function app = buildApp(defaults)
fig = uifigure( ...
    'Name', '反射式闪耀光栅 RCWA 计算界面', ...
    'Position', [80, 40, 1500, 900], ...
    'Color', [1, 1, 1]);

mainGrid = uigridlayout(fig, [1, 2]);
mainGrid.ColumnWidth = {470, '1x'};
mainGrid.RowHeight = {'1x'};
mainGrid.Padding = [12, 12, 12, 12];
mainGrid.ColumnSpacing = 14;

leftGrid = uigridlayout(mainGrid, [3, 1]);
leftGrid.Layout.Row = 1;
leftGrid.Layout.Column = 1;
leftGrid.RowHeight = {'1x', 130, 150};
leftGrid.RowSpacing = 10;
leftGrid.Padding = [0, 0, 0, 0];

tabGroup = uitabgroup(leftGrid);
tabGroup.Layout.Row = 1;
tabGroup.Layout.Column = 1;

basicTab = uitab(tabGroup, 'Title', '基本参数');
stackTab = uitab(tabGroup, 'Title', '材料与堆栈');
summaryTab = uitab(tabGroup, 'Title', '结果摘要');

app = struct();
app.fig = fig;

buildBasicTab(app, basicTab, defaults);
app = fig.UserData.app;
buildStackTab(app, stackTab, defaults);
app = fig.UserData.app;
buildSummaryTab(app, summaryTab, defaults);
app = fig.UserData.app;

actionPanel = uipanel(leftGrid, ...
    'Title', '运行与日志', ...
    'FontWeight', 'bold', ...
    'BackgroundColor', [0.985, 0.99, 1.0]);
actionPanel.Layout.Row = 2;
actionPanel.Layout.Column = 1;

actionGrid = uigridlayout(actionPanel, [2, 3]);
actionGrid.RowHeight = {38, '1x'};
actionGrid.ColumnWidth = {'1x', '1x', 96};
actionGrid.Padding = [10, 10, 10, 10];
actionGrid.RowSpacing = 8;
actionGrid.ColumnSpacing = 8;

app.runButton = uibutton(actionGrid, 'push', ...
    'Text', '开始计算', ...
    'FontWeight', 'bold', ...
    'BackgroundColor', [0.00, 0.36, 0.62], ...
    'FontColor', [1, 1, 1]);
app.runButton.Layout.Row = 1;
app.runButton.Layout.Column = 1;

app.resetButton = uibutton(actionGrid, 'push', ...
    'Text', '恢复默认');
app.resetButton.Layout.Row = 1;
app.resetButton.Layout.Column = 2;

app.refreshButton = uibutton(actionGrid, 'push', ...
    'Text', '刷新文件');
app.refreshButton.Layout.Row = 1;
app.refreshButton.Layout.Column = 3;

app.status = uitextarea(actionGrid, ...
    'Editable', 'off', ...
    'FontName', 'Microsoft YaHei UI', ...
    'Value', normalizeTextValue({'空闲。'}), ...
    'BackgroundColor', [0.99, 0.995, 1.0]);
app.status.Layout.Row = 2;
app.status.Layout.Column = [1, 3];

rightPanel = uipanel(mainGrid, ...
    'Title', '衍射效率曲线', ...
    'FontWeight', 'bold', ...
    'BackgroundColor', [1, 1, 1]);
rightPanel.Layout.Row = 1;
rightPanel.Layout.Column = 2;

rightGrid = uigridlayout(rightPanel, [2, 1]);
rightGrid.RowHeight = {42, '1x'};
rightGrid.Padding = [12, 8, 12, 12];

app.plotHeader = uilabel(rightGrid, ...
    'Text', '主闪耀级次反射效率随波长变化', ...
    'FontSize', 16, ...
    'FontWeight', 'bold', ...
    'HorizontalAlignment', 'center');
app.plotHeader.Layout.Row = 1;

app.ax = uiaxes(rightGrid);
app.ax.Layout.Row = 2;
styleAxes(app.ax);

fig.UserData = struct('app', app);

app.runButton.ButtonPushedFcn = @(~, ~) runSimulation(app);
app.convButton.ButtonPushedFcn = @(~, ~) runConvergenceStudy(app);
app.resetButton.ButtonPushedFcn = @(~, ~) resetDefaults(app);
app.refreshButton.ButtonPushedFcn = @(~, ~) refreshWorkspaceFiles(app);

app.coatingMode.ValueChangedFcn = @(~, ~) syncMaterialControls(app);
app.coatingFile.ValueChangedFcn = @(~, ~) syncMaterialControls(app);
app.coatingName.ValueChangedFcn = @(~, ~) syncMaterialControls(app);
app.substrateMode.ValueChangedFcn = @(~, ~) syncStackControls(app);
app.substrateFile.ValueChangedFcn = @(~, ~) syncStackControls(app);
app.substrateName.ValueChangedFcn = @(~, ~) syncStackControls(app);
app.referenceFile.ValueChangedFcn = @(~, ~) syncReferenceControls(app);
end

function buildBasicTab(app, parentTab, defaults)
grid = uigridlayout(parentTab, [3, 1]);
grid.RowHeight = {178, 220, '1x'};
grid.RowSpacing = 10;
grid.Padding = [10, 10, 10, 10];

wavePanel = uipanel(grid, 'Title', '波长扫描', 'FontWeight', 'bold');
wavePanel.Layout.Row = 1;
waveGrid = makeLabeledGrid(wavePanel, 4);
app.lambdaStart = addNumericField(waveGrid, 1, '起始波长 (um)', defaults.lambda_start);
app.lambdaStop = addNumericField(waveGrid, 2, '终止波长 (um)', defaults.lambda_stop);
app.lambdaPoints = addNumericField(waveGrid, 3, '采样点数', defaults.lambda_points);
app.thetaI = addNumericField(waveGrid, 4, '入射角 (deg)', defaults.theta_i_deg);

geoPanel = uipanel(grid, 'Title', '光栅几何', 'FontWeight', 'bold');
geoPanel.Layout.Row = 2;
geoGrid = makeLabeledGrid(geoPanel, 5);
app.lambdaC = addNumericField(geoGrid, 1, '中心波长 lambda_c (um)', defaults.lambda_c);
app.lineDensity = addNumericField(geoGrid, 2, '每毫米刻线数 (lines/mm)', defaults.line_density);
app.blazeOrder = addNumericField(geoGrid, 3, '提取级次 m', defaults.blaze_order);
app.nSuperstrate = addNumericField(geoGrid, 4, '入射介质折射率', defaults.n_superstrate);
app.polarization = addDropDown(geoGrid, 5, '偏振态', ...
    {'TE', 'TM', '非偏振'}, defaults.polarization);

notePanel = uipanel(grid, 'Title', '几何说明', 'FontWeight', 'bold');
notePanel.Layout.Row = 3;
noteGrid = makeLabeledGrid(notePanel, 2);
noteGrid.RowHeight = {26, 120};
app.periodInfo = addValueLabel(noteGrid, 1, '周期 d', sprintf('%.6f um', defaults.grating_period));
app.basicInfo = addTextArea(noteGrid, 2, '说明', { ...
    '界面中的 blaze 角为几何闪耀角，不是中心波长对应的衍射角。', ...
    '槽深使用 h = d * tan(theta_B) 估算。', ...
    '如果 m 取负，几何计算仍按 |m| 生成设计角度，只改变提取级次。'});
app.basicInfo.Editable = 'off';

app.fig.UserData = struct('app', app);
end

function buildStackTab(app, parentTab, defaults)
grid = uigridlayout(parentTab, [3, 1]);
grid.RowHeight = {290, 220, '1x'};
grid.RowSpacing = 10;
grid.Padding = [10, 10, 10, 10];

coatPanel = uipanel(grid, 'Title', '镀层材料', 'FontWeight', 'bold');
coatPanel.Layout.Row = 1;
coatGrid = makeLabeledGrid(coatPanel, 7);
coatGrid.RowHeight = {26, 26, 26, 26, 26, 26, 96};
app.coatingMode = addDropDown(coatGrid, 1, '输入方式', ...
    {'数据库材料', '本地CSV材料', '自定义 n,k'}, defaults.material_mode);
app.coatingName = addDropDown(coatGrid, 2, '数据库材料', ...
    materialCatalog(), defaults.material_name);
app.coatingFile = addDropDown(coatGrid, 3, '本地CSV文件', ...
    csvMaterialCatalog(), defaults.material_file);
app.nReal = addNumericField(coatGrid, 4, '折射率实部 n', defaults.n_real);
app.kImag = addNumericField(coatGrid, 5, '消光系数 k', defaults.k_imag);
app.coatingThickness = addNumericField(coatGrid, 6, '保形镀层厚度 (法向, um)', defaults.coating_thickness);
app.coatingPreview = addTextArea(coatGrid, 7, '材料预览', {'等待选择材料。'});
app.coatingPreview.Editable = 'off';

subPanel = uipanel(grid, 'Title', '基底材料', 'FontWeight', 'bold');
subPanel.Layout.Row = 2;
subGrid = makeLabeledGrid(subPanel, 6);
subGrid.RowHeight = {26, 26, 26, 26, 26, 96};
app.substrateMode = addDropDown(subGrid, 1, '输入方式', ...
    {'数据库材料', '本地CSV材料', '自定义 n,k'}, defaults.substrate_mode);
app.substrateName = addDropDown(subGrid, 2, '数据库材料', ...
    substrateCatalog(), defaults.substrate_name);
app.substrateFile = addDropDown(subGrid, 3, '本地CSV文件', ...
    csvMaterialCatalog(), defaults.substrate_file);
app.substrateNReal = addNumericField(subGrid, 4, '折射率实部 n', defaults.substrate_n_real);
app.substrateKImag = addNumericField(subGrid, 5, '消光系数 k', defaults.substrate_k_imag);
app.substratePreview = addTextArea(subGrid, 6, '材料预览', {'BK7 可直接使用 Sellmeier 色散。'});
app.substratePreview.Editable = 'off';

numPanel = uipanel(grid, 'Title', 'RCWA 离散参数', 'FontWeight', 'bold');
numPanel.Layout.Row = 3;
numGrid = makeLabeledGrid(numPanel, 3);
numGrid.RowHeight = {26, 26, 98};
app.nLayers = addNumericField(numGrid, 1, '阶梯层数', defaults.n_layers);
app.nHarmonics = addNumericField(numGrid, 2, '单侧谐波数', defaults.n_harmonics);
app.infoText = addTextArea(numGrid, 3, '说明', { ...
    '闪耀结构在 RCWA 中按 substrate / coating / air 三材料阶梯截面近似。', ...
    '膜厚输入为沿 blaze 斜面的法向厚度，程序会自动换算竖直等效厚度。', ...
    '当前模型为保形镀膜 blaze 光栅，不再使用底部额外均匀薄膜近似。'});
app.infoText.Editable = 'off';

app.fig.UserData = struct('app', app);
end

function buildSummaryTab(app, parentTab, defaults)
grid = uigridlayout(parentTab, [3, 1]);
grid.RowHeight = {220, 170, '1x'};
grid.RowSpacing = 10;
grid.Padding = [10, 10, 10, 10];

summaryPanel = uipanel(grid, 'Title', '几何参数与结果摘要', 'FontWeight', 'bold');
summaryPanel.Layout.Row = 1;
summaryGrid = uigridlayout(summaryPanel, [8, 2]);
summaryGrid.RowHeight = {26, 26, 26, 26, 26, 26, 26, '1x'};
summaryGrid.ColumnWidth = {155, '1x'};
summaryGrid.Padding = [10, 10, 10, 10];
summaryGrid.RowSpacing = 6;

makeSummaryLabel(summaryGrid, 1, '闪耀角');
app.thetaBLabel = makeValueLabel(summaryGrid, 1);
makeSummaryLabel(summaryGrid, 2, '中心衍射角');
app.thetaDLabel = makeValueLabel(summaryGrid, 2);
makeSummaryLabel(summaryGrid, 3, '槽深 h');
app.depthLabel = makeValueLabel(summaryGrid, 3);
makeSummaryLabel(summaryGrid, 4, '主级次');
app.orderLabel = makeValueLabel(summaryGrid, 4);
makeSummaryLabel(summaryGrid, 5, '峰值效率');
app.peakEtaLabel = makeValueLabel(summaryGrid, 5);
makeSummaryLabel(summaryGrid, 6, '峰值波长');
app.peakLambdaLabel = makeValueLabel(summaryGrid, 6);
makeSummaryLabel(summaryGrid, 7, '能量诊断');
app.energyLabel = makeValueLabel(summaryGrid, 7);
app.resultNote = uitextarea(summaryGrid, ...
    'Editable', 'off', ...
    'FontName', 'Microsoft YaHei UI', ...
    'Value', normalizeTextValue({'运行后将在此显示结果摘要。'}), ...
    'BackgroundColor', [1, 1, 1]);
app.resultNote.Layout.Row = 8;
app.resultNote.Layout.Column = [1, 2];

convPanel = uipanel(grid, 'Title', '收敛测试', 'FontWeight', 'bold');
convPanel.Layout.Row = 2;
convGrid = uigridlayout(convPanel, [4, 2]);
convGrid.RowHeight = {26, 26, 34, '1x'};
convGrid.ColumnWidth = {160, '1x'};
convGrid.Padding = [10, 10, 10, 10];
convGrid.RowSpacing = 7;
convGrid.ColumnSpacing = 8;
app.convLayers = addTextField(convGrid, 1, '层数列表', defaults.conv_layers);
app.convHarmonics = addTextField(convGrid, 2, '谐波列表', defaults.conv_harmonics);
convLabel = uilabel(convGrid, ...
    'Text', '执行测试', ...
    'HorizontalAlignment', 'right');
convLabel.Layout.Row = 3;
convLabel.Layout.Column = 1;
app.convButton = uibutton(convGrid, 'push', ...
    'Text', '运行收敛测试');
app.convButton.Layout.Row = 3;
app.convButton.Layout.Column = 2;
app.convNote = addTextArea(convGrid, 4, '说明', { ...
    '输入逗号分隔的层数和谐波数，例如 60,80,100。', ...
    '主计算仍然使用左侧当前输入的 n_layers / n_harmonics。', ...
    '收敛测试会扫所有组合，并在右图叠加主级次曲线。'});
app.convNote.Editable = 'off';

refPanel = uipanel(grid, 'Title', '参考曲线对比', 'FontWeight', 'bold');
refPanel.Layout.Row = 3;
refGrid = makeLabeledGrid(refPanel, 3);
refGrid.RowHeight = {26, 26, 120};
app.referenceFile = addDropDown(refGrid, 1, '参考文件', ...
    referenceFileCatalog(), defaults.reference_file);
app.referenceHint = addValueLabel(refGrid, 2, '状态', '未加载参考数据');
app.referencePreview = addTextArea(refGrid, 3, '说明', { ...
    '如果选择本地 xlsx 参考表，程序会自动叠加到右侧曲线上。', ...
    '当前兼容列格式：TE主级次/波长/TE总效率，以及 TM 对应三列。'});
app.referencePreview.Editable = 'off';

app.fig.UserData = struct('app', app);
end

function layout = makeLabeledGrid(parent, numRows)
layout = uigridlayout(parent, [numRows, 2]);
layout.ColumnWidth = {190, '1x'};
layout.RowHeight = repmat({26}, 1, numRows);
layout.RowSpacing = 7;
layout.Padding = [10, 10, 10, 10];
end

function field = addNumericField(parent, rowIdx, labelText, defaultValue)
label = uilabel(parent, ...
    'Text', labelText, ...
    'HorizontalAlignment', 'right');
label.Layout.Row = rowIdx;
label.Layout.Column = 1;

field = uieditfield(parent, 'numeric', ...
    'Value', defaultValue);
field.Layout.Row = rowIdx;
field.Layout.Column = 2;
end

function field = addTextField(parent, rowIdx, labelText, defaultValue)
label = uilabel(parent, ...
    'Text', labelText, ...
    'HorizontalAlignment', 'right');
label.Layout.Row = rowIdx;
label.Layout.Column = 1;

field = uieditfield(parent, 'text', ...
    'Value', char(defaultValue));
field.Layout.Row = rowIdx;
field.Layout.Column = 2;
end

function dd = addDropDown(parent, rowIdx, labelText, items, defaultValue)
label = uilabel(parent, ...
    'Text', labelText, ...
    'HorizontalAlignment', 'right');
label.Layout.Row = rowIdx;
label.Layout.Column = 1;

items = ensureCellstr(items);
dd = uidropdown(parent, ...
    'Items', items, ...
    'Value', initialDropDownValue(items, defaultValue));
dd.Layout.Row = rowIdx;
dd.Layout.Column = 2;
end

function ta = addTextArea(parent, rowIdx, labelText, defaultValue)
label = uilabel(parent, ...
    'Text', labelText, ...
    'HorizontalAlignment', 'right');
label.Layout.Row = rowIdx;
label.Layout.Column = 1;

ta = uitextarea(parent, ...
    'Value', normalizeTextValue(defaultValue), ...
    'FontName', 'Microsoft YaHei UI');
ta.Layout.Row = rowIdx;
ta.Layout.Column = 2;
end

function label = addValueLabel(parent, rowIdx, labelText, valueText)
labelLeft = uilabel(parent, ...
    'Text', labelText, ...
    'HorizontalAlignment', 'right');
labelLeft.Layout.Row = rowIdx;
labelLeft.Layout.Column = 1;

label = uilabel(parent, ...
    'Text', valueText, ...
    'HorizontalAlignment', 'left');
label.Layout.Row = rowIdx;
label.Layout.Column = 2;
end

function label = makeSummaryLabel(parent, rowIdx, textValue)
label = uilabel(parent, ...
    'Text', textValue, ...
    'HorizontalAlignment', 'right', ...
    'FontWeight', 'bold');
label.Layout.Row = rowIdx;
label.Layout.Column = 1;
end

function label = makeValueLabel(parent, rowIdx)
label = uilabel(parent, ...
    'Text', '-', ...
    'HorizontalAlignment', 'left');
label.Layout.Row = rowIdx;
label.Layout.Column = 2;
end

function styleAxes(ax)
ax.FontName = 'Times New Roman';
ax.FontSize = 15;
ax.LineWidth = 1.0;
ax.Box = 'on';
ax.XGrid = 'on';
ax.YGrid = 'on';
ax.XMinorGrid = 'on';
ax.YMinorGrid = 'on';
ax.GridAlpha = 0.18;
ax.MinorGridAlpha = 0.08;
ax.Color = [1, 1, 1];
ax.NextPlot = 'replacechildren';
try
    ax.Toolbar.Visible = 'off';
catch
end
end

function refreshWorkspaceFiles(app)
csvItems = csvMaterialCatalog();
refItems = referenceFileCatalog();

app.coatingFile.Items = ensureCellstr(csvItems);
safeDropDownValue(app.coatingFile, app.coatingFile.Value);
app.substrateFile.Items = ensureCellstr(csvItems);
safeDropDownValue(app.substrateFile, app.substrateFile.Value);
app.referenceFile.Items = ensureCellstr(refItems);
safeDropDownValue(app.referenceFile, app.referenceFile.Value);

syncAllMaterialControls(app);
syncReferenceControls(app);

setStatus(app, { ...
    '已刷新工作区中的 CSV 与 XLSX 文件列表。', ...
    sprintf('当前检测到 %d 个 CSV 文件、%d 个 XLSX 文件。', ...
    max(0, numel(csvItems) - 1), max(0, numel(refItems) - 1))});
end

function syncAllMaterialControls(app)
syncMaterialControls(app);
syncStackControls(app);
end

function syncMaterialControls(app)
mode = char(app.coatingMode.Value);

app.coatingName.Enable = onOff(strcmp(mode, '数据库材料'));
app.coatingFile.Enable = onOff(strcmp(mode, '本地CSV材料'));
app.nReal.Enable = onOff(strcmp(mode, '自定义 n,k'));
app.kImag.Enable = onOff(strcmp(mode, '自定义 n,k'));

selection = resolveMaterialSelection(mode, char(app.coatingName.Value), ...
    char(app.coatingFile.Value), app.nReal.Value, app.kImag.Value);
app.coatingPreview.Value = normalizeTextValue(selection.preview);
end

function syncStackControls(app)
mode = char(app.substrateMode.Value);

app.substrateName.Enable = onOff(strcmp(mode, '数据库材料'));
app.substrateFile.Enable = onOff(strcmp(mode, '本地CSV材料'));
app.substrateNReal.Enable = onOff(strcmp(mode, '自定义 n,k'));
app.substrateKImag.Enable = onOff(strcmp(mode, '自定义 n,k'));

selection = resolveMaterialSelection(mode, char(app.substrateName.Value), ...
    char(app.substrateFile.Value), app.substrateNReal.Value, app.substrateKImag.Value);
app.substratePreview.Value = normalizeTextValue(selection.preview);
end

function syncReferenceControls(app)
selectedFile = char(app.referenceFile.Value);
if isPlaceholderItem(selectedFile)
    app.referenceHint.Text = '未加载参考数据';
    app.referencePreview.Value = normalizeTextValue({ ...
        '如果选择本地 xlsx 参考表，程序会自动叠加到右侧曲线上。', ...
        '当前兼容列格式：TE主级次/波长/TE总效率，以及 TM 对应三列。'});
    return;
end

app.referenceHint.Text = '已选择参考文件';
app.referencePreview.Value = normalizeTextValue({ ...
    ['文件：' selectedFile], ...
    '程序将在计算后自动解析并计算 RMSE。'});
end

function selection = resolveMaterialSelection(mode, dbName, fileName, nReal, kImag)
selection = struct();
selection.mode = mode;
selection.name = '';
selection.file = '';
selection.n_real = nReal;
selection.k_imag = kImag;
selection.preview = {};

switch mode
    case '数据库材料'
        selection.name = dbName;
        selection.preview = { ...
            ['数据库材料：' dbName], ...
            '仿真时将在每个采样波长自动计算 n(lambda), k(lambda)。'};
    case '本地CSV材料'
        selection.file = fileName;
        if isPlaceholderItem(fileName)
            selection.preview = { ...
                '尚未选择 CSV 文件。', ...
                '请将材料文件放在当前工作区后点击“刷新文件”。'};
        else
            selection.preview = { ...
                ['CSV 文件：' fileName], ...
                '仿真时使用 pchip 插值计算每个采样点的 n(lambda), k(lambda)。'};
        end
    otherwise
        selection.preview = { ...
            sprintf('自定义常数：n = %.6f, k = %.6f', nReal, kImag), ...
            '整个波段内采用常数复折射率。'};
end
end

function items = materialCatalog()
items = { ...
    '铝 Al (Rakic 1998)', ...
    '金 Au (Rakic 1998)', ...
    '银 Ag (Rakic 1998)', ...
    '铬 Cr (Rakic 1998)', ...
    '氧化镁 MgO (Stephens-Malitson)', ...
    'BK7 (Sellmeier)', ...
    '石英 SiO2 (Sellmeier)', ...
    '空气 Air'};
end

function items = substrateCatalog()
items = { ...
    'BK7 (Sellmeier)', ...
    '石英 SiO2 (Sellmeier)', ...
    '空气 Air', ...
    '氧化镁 MgO (Stephens-Malitson)', ...
    '铝 Al (Rakic 1998)', ...
    '金 Au (Rakic 1998)', ...
    '银 Ag (Rakic 1998)', ...
    '铬 Cr (Rakic 1998)'};
end

function items = csvMaterialCatalog()
files = workspaceFilesByExtension('.csv');
items = [{'未选择'}; files(:)];
end

function items = referenceFileCatalog()
files = workspaceFilesByExtension('.xlsx');
items = [{'不加载参考曲线'}; files(:)];
end

function files = workspaceFilesByExtension(ext)
root = workspaceRoot();
listing = dir(fullfile(root, ['*' ext]));
files = cell(numel(listing), 1);
for idx = 1:numel(listing)
    files{idx, 1} = listing(idx).name;
end
if isempty(files)
    files = {};
end
end

function pathStr = defaultWorkspaceMaterialFile(preferredName)
root = workspaceRoot();
candidate = fullfile(root, preferredName);
if exist(candidate, 'file')
    pathStr = preferredName;
else
    files = workspaceFilesByExtension('.csv');
    if isempty(files)
        pathStr = '未选择';
    else
        pathStr = files{1};
    end
end
end

function pathStr = defaultWorkspaceSubstrateFile()
files = workspaceFilesByExtension('.csv');
matchIdx = [];
for idx = 1:numel(files)
    if ~isempty(strfind(lower(files{idx}), 'si'))
        matchIdx = idx;
        break;
    end
end
if isempty(matchIdx)
    pathStr = '未选择';
else
    pathStr = files{matchIdx};
end
end

function pathStr = defaultReferenceFileSelection()
files = workspaceFilesByExtension('.xlsx');
if isempty(files)
    pathStr = '不加载参考曲线';
else
    pathStr = files{1};
end
end

function root = workspaceRoot()
root = fileparts(mfilename('fullpath'));
end

function safeDropDownValue(dd, proposedValue)
items = dd.Items;
if any(strcmp(items, proposedValue))
    dd.Value = proposedValue;
else
    dd.Value = items{1};
end
end

function value = initialDropDownValue(items, defaultValue)
defaultValue = char(defaultValue);
if any(strcmp(items, defaultValue))
    value = defaultValue;
else
    value = items{1};
end
end

function out = onOff(tf)
if tf
    out = 'on';
else
    out = 'off';
end
end

function tf = isPlaceholderItem(value)
tf = strcmp(value, '未选择') || strcmp(value, '不加载参考曲线');
end

function items = ensureCellstr(items)
if ischar(items)
    items = {items};
elseif isstring(items)
    items = cellstr(items(:));
elseif iscell(items)
    items = reshape(items, [], 1);
    for idx = 1:numel(items)
        if isstring(items{idx})
            items{idx} = char(items{idx});
        elseif ~ischar(items{idx})
            items{idx} = char(string(items{idx}));
        end
    end
else
    items = cellstr(string(items(:)));
end
end

function resetDefaults(app)
defaults = app.fig.UserData.defaults;

app.lambdaStart.Value = defaults.lambda_start;
app.lambdaStop.Value = defaults.lambda_stop;
app.lambdaPoints.Value = defaults.lambda_points;
app.thetaI.Value = defaults.theta_i_deg;
app.lambdaC.Value = defaults.lambda_c;
app.lineDensity.Value = defaults.line_density;
app.blazeOrder.Value = defaults.blaze_order;
app.nSuperstrate.Value = defaults.n_superstrate;
app.polarization.Value = defaults.polarization;

app.coatingMode.Value = defaults.material_mode;
safeDropDownValue(app.coatingName, defaults.material_name);
safeDropDownValue(app.coatingFile, defaults.material_file);
app.nReal.Value = defaults.n_real;
app.kImag.Value = defaults.k_imag;
app.coatingThickness.Value = defaults.coating_thickness;

app.substrateMode.Value = defaults.substrate_mode;
safeDropDownValue(app.substrateName, defaults.substrate_name);
safeDropDownValue(app.substrateFile, defaults.substrate_file);
app.substrateNReal.Value = defaults.substrate_n_real;
app.substrateKImag.Value = defaults.substrate_k_imag;

app.nLayers.Value = defaults.n_layers;
app.nHarmonics.Value = defaults.n_harmonics;
app.convLayers.Value = defaults.conv_layers;
app.convHarmonics.Value = defaults.conv_harmonics;
safeDropDownValue(app.referenceFile, defaults.reference_file);

cla(app.ax);
styleAxes(app.ax);
app.fig.UserData.lastResult = [];
app.fig.UserData.lastConvergence = [];

syncAllMaterialControls(app);
syncReferenceControls(app);
setStatus(app, { ...
    '已恢复默认参数。', ...
    '如果需要重新计算，请点击“开始计算”。'});
updateSummary(app, defaults, []);
end

function runSimulation(app)
try
    params = collectParameters(app);
catch ME
    uialert(app.fig, ME.message, '输入错误');
    setStatus(app, {'输入参数校验失败。', ME.message});
    return;
end

app.periodInfo.Text = sprintf('%.6f um', params.grating_period);
setStatus(app, { ...
    '正在进行 RCWA 波长扫描...', ...
    sprintf('范围 %.4f - %.4f um，共 %d 点。', ...
    params.lambda_range(1), params.lambda_range(end), numel(params.lambda_range)), ...
    sprintf('结构：%s / 阶梯闪耀层 / %.4f um 镀层 / %s', ...
    params.superstrate_label, params.coating_thickness, params.substrate_label), ...
    sprintf('离散：%d 层，单侧 %d 谐波。', params.n_layers, params.n_harmonics)});
drawnow();

try
    timerStart = tic;
    result = runRcwaSweep(params);
    result = attachReferenceComparison(params, result);
    elapsedTime = toc(timerStart);
catch ME
    uialert(app.fig, ME.message, '求解错误');
    setStatus(app, {'RCWA 求解过程中出现错误。', ME.message});
    return;
end

plotResult(app.ax, params, result);
app.plotHeader.Text = '主闪耀级次反射效率随波长变化';
updateSummary(app, params, result);
app.fig.UserData.lastResult = result;

statusLines = { ...
    sprintf('计算完成，用时 %.3f s。', elapsedTime), ...
    sprintf('闪耀角 %.4f deg，槽深 %.6f um。', ...
    result.theta_b_deg, result.groove_depth), ...
    sprintf('峰值效率 %.3f %% @ %.4f um。', ...
    100 * result.peak_efficiency, result.peak_wavelength)};
if isfield(result, 'reference') && result.reference.loaded
    statusLines{end + 1, 1} = referenceStatusLine(result.reference);
end
setStatus(app, statusLines);
end

function runConvergenceStudy(app)
try
    params = collectParameters(app);
    layerList = unique(parseIntegerList(app.convLayers.Value, '层数列表'), 'stable');
    harmonicList = unique(parseIntegerList(app.convHarmonics.Value, '谐波列表'), 'stable');
catch ME
    uialert(app.fig, ME.message, '输入错误');
    setStatus(app, {'收敛测试参数无效。', ME.message});
    return;
end

layerList = unique([params.n_layers, layerList], 'stable');
harmonicList = unique([params.n_harmonics, harmonicList], 'stable');
pairCount = numel(layerList) * numel(harmonicList);
setStatus(app, { ...
    '正在执行 RCWA 收敛测试...', ...
    sprintf('层数集合：%s', strjoin(cellstr(string(layerList)), ', ')), ...
    sprintf('谐波集合：%s', strjoin(cellstr(string(harmonicList)), ', ')), ...
    sprintf('总组合数：%d', pairCount)});
drawnow();

studies = repmat(struct( ...
    'n_layers', 0, ...
    'n_harmonics', 0, ...
    'params', [], ...
    'result', []), pairCount, 1);

comboIdx = 0;
timerStart = tic;
try
    for layerIdx = 1:numel(layerList)
        for harmIdx = 1:numel(harmonicList)
            comboIdx = comboIdx + 1;
            sweepParams = params;
            sweepParams.n_layers = layerList(layerIdx);
            sweepParams.n_harmonics = harmonicList(harmIdx);
            if sweepParams.n_harmonics < abs(sweepParams.blaze_order)
                error('收敛测试中的谐波数必须覆盖目标级次。');
            end

            studies(comboIdx).n_layers = sweepParams.n_layers;
            studies(comboIdx).n_harmonics = sweepParams.n_harmonics;
            studies(comboIdx).params = sweepParams;
            studies(comboIdx).result = attachReferenceComparison(sweepParams, runRcwaSweep(sweepParams));
        end
    end
catch ME
    uialert(app.fig, ME.message, '收敛测试错误');
    setStatus(app, {'收敛测试中断。', ME.message});
    return;
end

elapsedTime = toc(timerStart);
plotConvergenceStudy(app.ax, params, studies);
app.plotHeader.Text = 'RCWA 收敛测试';
app.fig.UserData.lastConvergence = studies;

baseIdx = find([studies.n_layers] == params.n_layers & [studies.n_harmonics] == params.n_harmonics, 1, 'first');
if ~isempty(baseIdx)
    app.fig.UserData.lastResult = studies(baseIdx).result;
    updateSummary(app, params, studies(baseIdx).result);
end

convLines = convergenceSummaryLines(studies, params);
app.convNote.Value = normalizeTextValue(convLines);
statusLines = {sprintf('收敛测试完成，用时 %.3f s。', elapsedTime)};
statusLines = [statusLines; convLines(1:min(3, numel(convLines)))];
setStatus(app, statusLines);
end

function params = collectParameters(app)
params = struct();

params.lambda_start = app.lambdaStart.Value;
params.lambda_stop = app.lambdaStop.Value;
params.lambda_points = round(app.lambdaPoints.Value);
params.theta_i_deg = app.thetaI.Value;
params.lambda_c = app.lambdaC.Value;
params.line_density = app.lineDensity.Value;
params.blaze_order = round(app.blazeOrder.Value);
params.n_superstrate = app.nSuperstrate.Value;
params.polarization_label = char(app.polarization.Value);

params.material_mode = char(app.coatingMode.Value);
params.material_name = char(app.coatingName.Value);
params.material_file = char(app.coatingFile.Value);
params.n_real = app.nReal.Value;
params.k_imag = app.kImag.Value;
params.coating_thickness = app.coatingThickness.Value;

params.substrate_mode = char(app.substrateMode.Value);
params.substrate_name = char(app.substrateName.Value);
params.substrate_file = char(app.substrateFile.Value);
params.substrate_n_real = app.substrateNReal.Value;
params.substrate_k_imag = app.substrateKImag.Value;

params.n_layers = round(app.nLayers.Value);
params.n_harmonics = round(app.nHarmonics.Value);
params.geometry_samples = app.fig.UserData.defaults.geometry_samples;
params.reference_file = char(app.referenceFile.Value);

if strcmp(params.polarization_label, '非偏振')
    params.polarization = 'Unpolarized';
else
    params.polarization = params.polarization_label;
end

if params.lambda_start <= 0 || params.lambda_stop <= 0
    error('起始波长和终止波长都必须为正数。');
end
if params.lambda_stop <= params.lambda_start
    error('终止波长必须大于起始波长。');
end
if params.lambda_points < 2
    error('采样点数至少需要为 2。');
end
if params.line_density <= 0 || params.lambda_c <= 0
    error('中心波长与刻线数都必须为正数。');
end
if params.blaze_order == 0
    error('提取级次 m 不能为 0。');
end
if abs(params.theta_i_deg) >= 89.9
    error('入射角绝对值必须小于 89.9 度。');
end
if params.n_superstrate <= 0
    error('入射介质折射率必须为正数。');
end
if params.coating_thickness < 0
    error('镀层厚度不能为负数。');
end
if params.n_layers < 1
    error('阶梯层数至少应为 1。');
end
if params.n_harmonics < abs(params.blaze_order)
    error('单侧谐波数必须覆盖目标级次。');
end

params.grating_period = 1000 / params.line_density;
params.lambda_range = linspace(params.lambda_start, params.lambda_stop, params.lambda_points);
params.superstrate_label = sprintf('n=%.4f', params.n_superstrate);

params.coating_selection = resolveMaterialSelection( ...
    params.material_mode, params.material_name, params.material_file, ...
    params.n_real, params.k_imag);
params.substrate_selection = resolveMaterialSelection( ...
    params.substrate_mode, params.substrate_name, params.substrate_file, ...
    params.substrate_n_real, params.substrate_k_imag);

validateMaterialSelection(params.coating_selection, params.lambda_range, '镀层');
validateMaterialSelection(params.substrate_selection, params.lambda_range, '基底');

params.coating_label = selectionLabel(params.coating_selection);
params.substrate_label = selectionLabel(params.substrate_selection);
end

function validateMaterialSelection(selection, lambdaRange, labelText)
switch selection.mode
    case '本地CSV材料'
        if isPlaceholderItem(selection.file)
            error('%s材料当前选择了“本地CSV材料”，但还没有指定 CSV 文件。', labelText);
        end
        data = loadMaterialCsvData(resolveWorkspaceFile(selection.file));
        lambdaMin = min(data.lambda_um);
        lambdaMax = max(data.lambda_um);
        if lambdaRange(1) < lambdaMin || lambdaRange(end) > lambdaMax
            error('%s材料 CSV 波长范围不足：当前只覆盖 %.4f - %.4f um。', ...
                labelText, lambdaMin, lambdaMax);
        end
    case '自定义 n,k'
        if selection.n_real <= 0 || selection.k_imag < 0
            error('%s材料需要满足 n > 0 且 k >= 0。', labelText);
        end
end
end

function labelText = selectionLabel(selection)
switch selection.mode
    case '数据库材料'
        labelText = selection.name;
    case '本地CSV材料'
        labelText = selection.file;
    otherwise
        labelText = sprintf('自定义 n=%.3f, k=%.3f', selection.n_real, selection.k_imag);
end
end

function values = parseIntegerList(rawText, labelText)
if isstring(rawText)
    rawText = char(rawText);
end

tokens = regexp(rawText, '[,;，、\s]+', 'split');
tokens = tokens(~cellfun('isempty', tokens));
if isempty(tokens)
    error('%s不能为空。', labelText);
end

values = zeros(1, numel(tokens));
for idx = 1:numel(tokens)
    numericValue = str2double(tokens{idx});
    if ~isfinite(numericValue)
        error('%s中存在无法识别的数字：%s', labelText, tokens{idx});
    end
    numericValue = round(numericValue);
    if numericValue < 1
        error('%s中的数值必须为正整数。', labelText);
    end
    values(idx) = numericValue;
end
end

function result = runRcwaSweep(params)
thetaI = deg2rad(params.theta_i_deg);
[thetaB, thetaD, grooveDepth] = blazeGeometry( ...
    params.lambda_c, params.grating_period, params.blaze_order, thetaI);
coatingVerticalThickness = conformalVerticalThickness(params.coating_thickness, thetaB);
structureHeight = grooveDepth + coatingVerticalThickness;
geometryCache = buildConformalGeometryCache(params, thetaB, grooveDepth, structureHeight);

orders = (-params.n_harmonics:params.n_harmonics).';
numOrders = numel(orders);
targetIdx = find(orders == params.blaze_order, 1, 'first');

result = struct();
result.lambda = params.lambda_range(:).';
result.orders = orders;
result.theta_b_deg = rad2deg(thetaB);
result.theta_d_deg = rad2deg(thetaD);
result.groove_depth = grooveDepth;
result.coating_normal_thickness = params.coating_thickness;
result.coating_vertical_thickness = coatingVerticalThickness;
result.structure_height = structureHeight;
result.geometry_samples = geometryCache.num_samples;
result.target_index = targetIdx;
result.target_order = params.blaze_order;
result.mode_used = params.polarization;
result.efficiency_orders = zeros(numOrders, numel(result.lambda));

coatingNk = sampleSelectionDispersion(params.coating_selection, result.lambda);
substrateNk = sampleSelectionDispersion(params.substrate_selection, result.lambda);
result.coating_n = coatingNk.n;
result.coating_k = coatingNk.k;
result.substrate_n = substrateNk.n;
result.substrate_k = substrateNk.k;

polarSet = polarizationSet(params.polarization);
for polIdx = 1:numel(polarSet)
    polName = polarSet{polIdx};
    etaOrders = zeros(numOrders, numel(result.lambda));
    etaMain = zeros(1, numel(result.lambda));
    totalReflectance = zeros(1, numel(result.lambda));
    bottomFlux = zeros(1, numel(result.lambda));
    lossTerm = zeros(1, numel(result.lambda));
    passivityExcess = zeros(1, numel(result.lambda));

    for lambdaIdx = 1:numel(result.lambda)
        nkCoating = [coatingNk.n(lambdaIdx), coatingNk.k(lambdaIdx)];
        nkSubstrate = [substrateNk.n(lambdaIdx), substrateNk.k(lambdaIdx)];
        pointResult = solveSingleWavelength( ...
            result.lambda(lambdaIdx), params, thetaI, thetaB, grooveDepth, ...
            polName, orders, nkCoating, nkSubstrate, geometryCache);

        etaOrders(:, lambdaIdx) = pointResult.eta_orders;
        etaMain(lambdaIdx) = pointResult.eta_orders(targetIdx);
        totalReflectance(lambdaIdx) = pointResult.total_reflectance;
        bottomFlux(lambdaIdx) = pointResult.bottom_flux;
        lossTerm(lambdaIdx) = pointResult.absorption_loss;
        passivityExcess(lambdaIdx) = pointResult.passivity_excess;
    end

    polKey = lower(polName);
    result.by_polarization.(polKey).eta_orders = etaOrders;
    result.by_polarization.(polKey).eta_main = etaMain;
    result.by_polarization.(polKey).total_reflectance = totalReflectance;
    result.by_polarization.(polKey).bottom_flux = bottomFlux;
    result.by_polarization.(polKey).absorption_loss = lossTerm;
    result.by_polarization.(polKey).passivity_excess = passivityExcess;
end

if strcmpi(params.polarization, 'Unpolarized')
    result.eta_main = 0.5 * ( ...
        result.by_polarization.te.eta_main + result.by_polarization.tm.eta_main);
    result.efficiency_orders = 0.5 * ( ...
        result.by_polarization.te.eta_orders + result.by_polarization.tm.eta_orders);
    result.total_reflectance = 0.5 * ( ...
        result.by_polarization.te.total_reflectance + result.by_polarization.tm.total_reflectance);
    result.bottom_flux = 0.5 * ( ...
        result.by_polarization.te.bottom_flux + result.by_polarization.tm.bottom_flux);
    result.absorption_loss = 0.5 * ( ...
        result.by_polarization.te.absorption_loss + result.by_polarization.tm.absorption_loss);
    result.passivity_excess = 0.5 * ( ...
        result.by_polarization.te.passivity_excess + result.by_polarization.tm.passivity_excess);
else
    polKey = lower(params.polarization);
    result.eta_main = result.by_polarization.(polKey).eta_main;
    result.efficiency_orders = result.by_polarization.(polKey).eta_orders;
    result.total_reflectance = result.by_polarization.(polKey).total_reflectance;
    result.bottom_flux = result.by_polarization.(polKey).bottom_flux;
    result.absorption_loss = result.by_polarization.(polKey).absorption_loss;
    result.passivity_excess = result.by_polarization.(polKey).passivity_excess;
end

[result.peak_efficiency, peakIdx] = max(result.eta_main);
result.peak_wavelength = result.lambda(peakIdx);
result.max_passivity_excess = max(result.passivity_excess);
result.center_index = nearestIndex(result.lambda, params.lambda_c);
end

function pointResult = solveSingleWavelength(lambda, params, thetaI, thetaB, grooveDepth, ...
    polarization, orders, nkCoating, nkSubstrate, geometryCache)

epsTop = params.n_superstrate ^ 2;
epsCoating = (nkCoating(1) - 1i * nkCoating(2)) ^ 2;
epsSubstrate = (nkSubstrate(1) - 1i * nkSubstrate(2)) ^ 2;

numOrders = numel(orders);
centerIdx = (numOrders + 1) / 2;
if abs(centerIdx - round(centerIdx)) > 1.0e-12
    error('谐波数设置导致中心级次索引不是整数。');
end
centerIdx = round(centerIdx);

k0 = 2 * pi / lambda;
kxNorm = params.n_superstrate * sin(thetaI) + orders * (lambda / params.grating_period);
Kx = diag(kxNorm);

[Wtop, Vtop, Ytop] = homogeneousRegion(kxNorm, epsTop, polarization);
[Wsub, Vsub, Ysub] = homogeneousRegion(kxNorm, epsSubstrate, polarization);
coatingVerticalThickness = conformalVerticalThickness(params.coating_thickness, thetaB);
structureHeight = grooveDepth + coatingVerticalThickness;

if structureHeight <= 1.0e-12
    Sglobal = interfaceScattering(Wtop, Vtop, Wsub, Vsub);
else
    layerThickness = structureHeight / params.n_layers;
    layerModes = cell(params.n_layers, 1);
    fullCoeffs = zeros(1, 4 * params.n_harmonics + 1);
    fullCoeffs(2 * params.n_harmonics + 1) = 1;
    for layerIdx = 1:params.n_layers
        subCoeffs = geometryCache.sub_coeffs(layerIdx, :);
        coatCoeffs = geometryCache.coat_coeffs(layerIdx, :);
        epsCoeffs = epsTop * fullCoeffs ...
            + (epsCoating - epsTop) * coatCoeffs ...
            + (epsSubstrate - epsTop) * subCoeffs;
        invCoeffs = (1 / epsTop) * fullCoeffs ...
            + ((1 / epsCoating) - (1 / epsTop)) * coatCoeffs ...
            + ((1 / epsSubstrate) - (1 / epsTop)) * subCoeffs;
        epsConv = toeplitzFromFourierCoefficients(epsCoeffs, params.n_harmonics);
        invEpsConv = toeplitzFromFourierCoefficients(invCoeffs, params.n_harmonics);
        layerModes{layerIdx} = layerEigenmodes(epsConv, invEpsConv, Kx, polarization);
    end

    Sglobal = interfaceScattering(Wtop, Vtop, layerModes{1}.W, layerModes{1}.V);
    for layerIdx = 1:params.n_layers
        Sglobal = redhefferStar(Sglobal, ...
            propagationScattering(layerModes{layerIdx}.q, layerThickness, k0));

        if layerIdx < params.n_layers
            nextMode = layerModes{layerIdx + 1};
            Snext = interfaceScattering( ...
                layerModes{layerIdx}.W, layerModes{layerIdx}.V, ...
                nextMode.W, nextMode.V);
            Sglobal = redhefferStar(Sglobal, Snext);
        end
    end

    Sglobal = redhefferStar(Sglobal, ...
        interfaceScattering(layerModes{end}.W, layerModes{end}.V, Wsub, Vsub));
end

incident = zeros(numOrders, 1);
incident(centerIdx) = 1;

reflected = Sglobal.S11 * incident;
transmitted = Sglobal.S21 * incident;

incidentAdmittance = real(Ytop(centerIdx));
if incidentAdmittance <= 0
    error('当前入射条件下入射介质导纳异常。');
end

etaOrders = zeros(numOrders, 1);
bottomOrders = zeros(numOrders, 1);
for idx = 1:numOrders
    scaleR = real(Ytop(idx)) / incidentAdmittance;
    if scaleR > 0
        etaOrders(idx) = scaleR * abs(reflected(idx)) ^ 2;
    end

    scaleT = real(Ysub(idx)) / incidentAdmittance;
    if scaleT > 0
        bottomOrders(idx) = scaleT * abs(transmitted(idx)) ^ 2;
    end
end

totalReflectance = sum(etaOrders);
bottomFlux = sum(bottomOrders);
powerBalance = totalReflectance + bottomFlux;
absorptionLoss = max(0, 1 - powerBalance);
passivityExcess = max(0, powerBalance - 1);

pointResult = struct();
pointResult.eta_orders = etaOrders;
pointResult.bottom_orders = bottomOrders;
pointResult.total_reflectance = totalReflectance;
pointResult.bottom_flux = bottomFlux;
pointResult.absorption_loss = absorptionLoss;
pointResult.passivity_excess = passivityExcess;
end

function [thetaB, thetaD, grooveDepth] = blazeGeometry(lambdaC, period, blazeOrder, thetaI)
sinThetaD = abs(blazeOrder) * lambdaC / period - sin(thetaI);
if abs(sinThetaD) > 1
    error(['当前 lambda_c、刻线数、入射角与级次的组合下，', ...
        '不存在实数中心衍射角。']);
end

thetaD = asin(sinThetaD);
thetaB = 0.5 * (thetaI + thetaD);
grooveDepth = period * tan(thetaB);
end

function verticalThickness = conformalVerticalThickness(normalThickness, thetaB)
cosTheta = abs(cos(thetaB));
if cosTheta < 1.0e-10
    error('闪耀角过于接近 90 度，无法稳定计算保形膜层的竖直等效厚度。');
end

verticalThickness = normalThickness / cosTheta;
end

function geometryCache = buildConformalGeometryCache(params, thetaB, grooveDepth, structureHeight)
if structureHeight <= 1.0e-12
    geometryCache = struct( ...
        'num_samples', 0, ...
        'sub_coeffs', zeros(0, 4 * params.n_harmonics + 1), ...
        'coat_coeffs', zeros(0, 4 * params.n_harmonics + 1));
    return;
end

sampleCount = recommendedGeometrySamples(params);
xNorm = ((0:sampleCount - 1) + 0.5) / sampleCount;
xPhys = params.grating_period * xNorm;
layerThickness = structureHeight / params.n_layers;
maxOrder = 2 * params.n_harmonics;

subCoeffs = zeros(params.n_layers, 2 * maxOrder + 1);
coatCoeffs = zeros(params.n_layers, 2 * maxOrder + 1);
for layerIdx = 1:params.n_layers
    zCenter = (layerIdx - 0.5) * layerThickness;
    [subMask, coatMask] = conformalLayerMasks( ...
        xPhys, zCenter, params.grating_period, grooveDepth, thetaB, params.coating_thickness);
    subCoeffs(layerIdx, :) = fourierCoefficientsFromMask(subMask, maxOrder);
    coatCoeffs(layerIdx, :) = fourierCoefficientsFromMask(coatMask, maxOrder);
end

geometryCache = struct();
geometryCache.num_samples = sampleCount;
geometryCache.sub_coeffs = subCoeffs;
geometryCache.coat_coeffs = coatCoeffs;
end

function sampleCount = recommendedGeometrySamples(params)
defaultSamples = 2048;
if isfield(params, 'geometry_samples') && ~isempty(params.geometry_samples)
    defaultSamples = params.geometry_samples;
end

target = max(defaultSamples, 32 * (2 * params.n_harmonics + 1));
sampleCount = 2 ^ nextpow2(target);
end

function [subMask, coatMask] = conformalLayerMasks(xPhys, zPhys, period, grooveDepth, thetaB, normalThickness)
verticalThickness = conformalVerticalThickness(normalThickness, thetaB);
subMask = zPhys >= (verticalThickness + grooveDepth * (xPhys / period));

if normalThickness <= 1.0e-14
    coatMask = false(size(xPhys));
    return;
end

distanceValue = distanceToPeriodicSawtoothBoundary( ...
    xPhys, zPhys, period, grooveDepth, verticalThickness);
coatMask = (~subMask) & (distanceValue <= normalThickness + 1.0e-12);
end

function distanceValue = distanceToPeriodicSawtoothBoundary(xPhys, zPhys, period, grooveDepth, verticalThickness)
distanceValue = inf(size(xPhys));
for shiftIdx = -1:1
    xShift = shiftIdx * period;
    distanceValue = min(distanceValue, pointToSegmentDistance( ...
        xPhys, zPhys, xShift, verticalThickness, xShift + period, verticalThickness + grooveDepth));
    distanceValue = min(distanceValue, pointToSegmentDistance( ...
        xPhys, zPhys, xShift, verticalThickness, xShift, verticalThickness + grooveDepth));
end
end

function distanceValue = pointToSegmentDistance(xValue, zValue, x1, z1, x2, z2)
vx = x2 - x1;
vz = z2 - z1;
segmentLength2 = vx ^ 2 + vz ^ 2;
if segmentLength2 <= 1.0e-20
    distanceValue = hypot(xValue - x1, zValue - z1);
    return;
end

projection = ((xValue - x1) * vx + (zValue - z1) * vz) / segmentLength2;
projection = min(max(projection, 0), 1);
closestX = x1 + projection * vx;
closestZ = z1 + projection * vz;
distanceValue = hypot(xValue - closestX, zValue - closestZ);
end

function coeffs = fourierCoefficientsFromMask(mask, maxOrder)
sampleCount = numel(mask);
mask = double(mask(:)).';
fftValue = fft(mask) / sampleCount;
orders = -maxOrder:maxOrder;
indices = mod(orders, sampleCount) + 1;
coeffs = fftValue(indices);
end

function convMatrix = toeplitzFromFourierCoefficients(coeffs, numHarmonics)
centerIndex = 2 * numHarmonics + 1;
firstColumn = coeffs(centerIndex:end).';
firstRow = coeffs(centerIndex:-1:1).';
convMatrix = toeplitz(firstColumn, firstRow);
end

function [epsConv, invEpsConv] = conformalLayerToeplitz(zCenter, grooveDepth, ...
    coatingVerticalThickness, epsAir, epsCoating, epsSubstrate, numHarmonics)

tol = 1.0e-12;
if grooveDepth <= tol
    if zCenter < coatingVerticalThickness - tol
        intervalEdges = [0, 1];
        epsValues = epsCoating;
    else
        intervalEdges = [0, 1];
        epsValues = epsSubstrate;
    end
else
    airToCoatingEdge = min(max(zCenter / grooveDepth, 0), 1);
    coatingToSubstrateEdge = min(max((zCenter - coatingVerticalThickness) / grooveDepth, 0), 1);
    coatingToSubstrateEdge = min(coatingToSubstrateEdge, airToCoatingEdge);

    intervalEdges = [0, coatingToSubstrateEdge, airToCoatingEdge, 1];
    epsValues = [epsSubstrate, epsCoating, epsAir];
end

epsConv = piecewiseToeplitz(intervalEdges, epsValues, numHarmonics);
invEpsConv = piecewiseToeplitz(intervalEdges, 1 ./ epsValues, numHarmonics);
end

function convMatrix = piecewiseToeplitz(intervalEdges, intervalValues, numHarmonics)
numOrders = 2 * numHarmonics + 1;
fourierOrders = -(numOrders - 1):(numOrders - 1);
coeffs = zeros(size(fourierOrders));

for intervalIdx = 1:numel(intervalValues)
    leftEdge = intervalEdges(intervalIdx);
    rightEdge = intervalEdges(intervalIdx + 1);
    intervalWidth = rightEdge - leftEdge;
    if intervalWidth <= 1.0e-14
        continue;
    end

    coeffs = coeffs + intervalValues(intervalIdx) * intervalWidth .* ...
        sinc(fourierOrders * intervalWidth) .* ...
        exp(-1i * pi * fourierOrders * (leftEdge + rightEdge));
end

firstColumn = coeffs(numOrders:end).';
firstRow = coeffs(numOrders:-1:1).';
convMatrix = toeplitz(firstColumn, firstRow);
end

function polarSet = polarizationSet(selectedPolarization)
if strcmpi(selectedPolarization, 'Unpolarized')
    polarSet = {'TE', 'TM'};
else
    polarSet = {char(selectedPolarization)};
end
end

function idx = nearestIndex(arrayValue, targetValue)
[~, idx] = min(abs(arrayValue - targetValue));
end

function anomalies = rayleighAnomalies(params)
orders = -6:6;
orders(orders == 0) = [];
thetaI = deg2rad(params.theta_i_deg);
anomalies = [];

for idx = 1:numel(orders)
    m = orders(idx);
    lambda1 = params.grating_period * (1 - params.n_superstrate * sin(thetaI)) / abs(m);
    lambda2 = params.grating_period * (1 + params.n_superstrate * sin(thetaI)) / abs(m);
    candidates = [lambda1, lambda2];
    for cIdx = 1:numel(candidates)
        lambdaVal = candidates(cIdx);
        if isreal(lambdaVal) && lambdaVal >= params.lambda_start && lambdaVal <= params.lambda_stop
            anomalies(end + 1, :) = [m, lambdaVal];
        end
    end
end

if ~isempty(anomalies)
    anomalies = sortrows(anomalies, 2);
end
end

function epsConv = permittivityToeplitz(fillFactor, eps0, eps1, numHarmonics)
numOrders = 2 * numHarmonics + 1;
fourierOrders = -(numOrders - 1):(numOrders - 1);

deltaEps = eps1 - eps0;
phaseShift = exp(-1i * pi * fourierOrders * fillFactor);
coeffs = deltaEps * fillFactor .* sinc(fourierOrders * fillFactor) .* phaseShift;
coeffs(numOrders) = eps0 + deltaEps * fillFactor;

firstColumn = coeffs(numOrders:end).';
firstRow = coeffs(numOrders:-1:1).';
epsConv = toeplitz(firstColumn, firstRow);
end

function invEpsConv = invPermittivityToeplitz(fillFactor, eps0, eps1, numHarmonics)
numOrders = 2 * numHarmonics + 1;
fourierOrders = -(numOrders - 1):(numOrders - 1);

invEps0 = 1 / eps0;
invEps1 = 1 / eps1;
deltaInvEps = invEps1 - invEps0;
phaseShift = exp(-1i * pi * fourierOrders * fillFactor);
coeffs = deltaInvEps * fillFactor .* sinc(fourierOrders * fillFactor) .* phaseShift;
coeffs(numOrders) = invEps0 + deltaInvEps * fillFactor;

firstColumn = coeffs(numOrders:end).';
firstRow = coeffs(numOrders:-1:1).';
invEpsConv = toeplitz(firstColumn, firstRow);
end

function mode = layerEigenmodes(epsConv, invEpsConv, Kx, polarization)
numOrders = size(epsConv, 1);
identityM = eye(numOrders);

switch upper(char(polarization))
    case 'TE'
        P = identityM;
        Q = epsConv - Kx * Kx;
    case 'TM'
        epsInvDirect = epsConv \ identityM;
        P = identityM - Kx * epsInvDirect * Kx;
        Q = identityM / invEpsConv;
    otherwise
        error('不支持的偏振类型：%s', polarization);
end

Omega2 = P * Q;
[W, D] = eig(Omega2);
q = stableBranch(sqrt(diag(D)));
q = regularizeVector(q);
V = Q * W * diag(1 ./ q);
mode = struct('W', W, 'V', V, 'q', q);
end

function [W, V, Y] = homogeneousRegion(kxNorm, epsilonRegion, polarization)
numOrders = numel(kxNorm);
W = eye(numOrders);
q = stableBranch(sqrt(epsilonRegion - kxNorm .^ 2));
q = regularizeVector(q);

switch upper(char(polarization))
    case 'TE'
        Y = q;
    case 'TM'
        Y = epsilonRegion ./ q;
    otherwise
        error('不支持的偏振类型：%s', polarization);
end

V = diag(Y);
end

function q = stableBranch(q)
tol = 1.0e-12;
for idx = 1:numel(q)
    if imag(q(idx)) > tol
        q(idx) = -q(idx);
    elseif abs(imag(q(idx))) <= tol && real(q(idx)) < 0
        q(idx) = -q(idx);
    end
end
end

function vec = regularizeVector(vec)
tol = 1.0e-12;
for idx = 1:numel(vec)
    if abs(vec(idx)) < tol
        vec(idx) = tol;
    end
end
end

function S = interfaceScattering(Wleft, Vleft, Wright, Vright)
systemMatrix = [Wleft, -Wright; Vleft, Vright];
rhsMatrix = [-Wleft, Wright; Vleft, Vright];
Sfull = systemMatrix \ rhsMatrix;
numOrders = size(Wleft, 1);

S = struct();
S.S11 = Sfull(1:numOrders, 1:numOrders);
S.S12 = Sfull(1:numOrders, numOrders + 1:end);
S.S21 = Sfull(numOrders + 1:end, 1:numOrders);
S.S22 = Sfull(numOrders + 1:end, numOrders + 1:end);
end

function S = propagationScattering(q, thickness, k0)
X = diag(exp(-1i * k0 * q * thickness));
numOrders = numel(q);
zeroM = zeros(numOrders);

S = struct();
S.S11 = zeroM;
S.S12 = X;
S.S21 = X;
S.S22 = zeroM;
end

function Sout = redhefferStar(Sa, Sb)
numOrders = size(Sa.S11, 1);
I = eye(numOrders);

leftSolve = I - Sb.S11 * Sa.S22;
rightSolve = I - Sa.S22 * Sb.S11;

Sout = struct();
Sout.S11 = Sa.S11 + Sa.S12 * (leftSolve \ (Sb.S11 * Sa.S21));
Sout.S12 = Sa.S12 * (leftSolve \ Sb.S12);
Sout.S21 = Sb.S21 * (rightSolve \ Sa.S21);
Sout.S22 = Sb.S22 + Sb.S21 * (rightSolve \ (Sa.S22 * Sb.S12));
end

function nk = sampleSelectionDispersion(selection, lambdaUm)
switch selection.mode
    case '数据库材料'
        [nValue, kValue] = materialOpticalConstants(selection.name, lambdaUm);
    case '本地CSV材料'
        csvPath = resolveWorkspaceFile(selection.file);
        csvData = loadMaterialCsvData(csvPath);
        [nValue, kValue] = interpolateMaterialCsvData(csvData, lambdaUm);
    otherwise
        nValue = selection.n_real + zeros(size(lambdaUm));
        kValue = selection.k_imag + zeros(size(lambdaUm));
end

nk = struct('n', nValue, 'k', kValue);
end

function csvData = loadMaterialCsvData(filePath)
tableValue = readtable(filePath);
headers = tableHeaders(tableValue);

lambdaIdx = locateHeaderIndex(headers, {'wavelengthnm', 'wavelength', 'lambdanm', 'wl', 'nm'});
nIdx = locateHeaderIndex(headers, {'n', 'refractiveindexn', 'realn'});
kIdx = locateHeaderIndex(headers, {'k', 'imagk', 'extinctioncoefficient', 'extinction'});

if isempty(lambdaIdx) || isempty(nIdx) || isempty(kIdx)
    error('无法从 CSV 中识别 wavelength / n / k 列：%s', filePath);
end

lambdaRaw = tableValue{:, lambdaIdx};
nRaw = tableValue{:, nIdx};
kRaw = tableValue{:, kIdx};

lambdaRaw = cellColumnToNumeric(lambdaRaw);
nRaw = cellColumnToNumeric(nRaw);
kRaw = cellColumnToNumeric(kRaw);

lambdaScale = 1.0;
headerToken = normalizeHeaderToken(headers{lambdaIdx});
if ~isempty(strfind(headerToken, 'nm'))
    lambdaScale = 1.0e-3;
end

lambdaUm = lambdaRaw * lambdaScale;
[lambdaUm, sortIdx] = sort(lambdaUm(:));
nValue = nRaw(sortIdx);
kValue = abs(kRaw(sortIdx));

validMask = isfinite(lambdaUm) & isfinite(nValue) & isfinite(kValue);
csvData = struct();
csvData.lambda_um = lambdaUm(validMask);
csvData.n = nValue(validMask);
csvData.k = kValue(validMask);
end

function [nInterp, kInterp] = interpolateMaterialCsvData(csvData, lambdaUm)
nInterp = interp1(csvData.lambda_um, csvData.n, lambdaUm, 'pchip');
kInterp = interp1(csvData.lambda_um, csvData.k, lambdaUm, 'pchip');
end

function headers = tableHeaders(tableValue)
headers = tableValue.Properties.VariableNames;
if isempty(headers)
    headers = cell(1, width(tableValue));
    for idx = 1:width(tableValue)
        headers{idx} = sprintf('column_%d', idx);
    end
end
end

function idx = locateHeaderIndex(headers, candidates)
idx = [];
for headerIdx = 1:numel(headers)
    token = normalizeHeaderToken(headers{headerIdx});
    for candidateIdx = 1:numel(candidates)
        if strcmp(token, candidates{candidateIdx}) || ~isempty(strfind(token, candidates{candidateIdx}))
            idx = headerIdx;
            return;
        end
    end
end
end

function token = normalizeHeaderToken(rawHeader)
token = lower(char(rawHeader));
token = regexprep(token, '[^a-z0-9]', '');
end

function filePath = resolveWorkspaceFile(fileName)
filePath = fullfile(workspaceRoot(), fileName);
if ~exist(filePath, 'file')
    error('找不到文件：%s', fileName);
end
end

function [nValue, kValue] = materialOpticalConstants(materialName, lambdaUm)
lambdaUm = lambdaUm(:).';
lowerName = lower(materialName);

if ~isempty(strfind(lowerName, 'al '))
    epsilonValue = rakicLorentzDrudeEpsilon('Al', lambdaUm);
    [nValue, kValue] = epsilonToNk(epsilonValue);
elseif ~isempty(strfind(lowerName, 'au '))
    epsilonValue = rakicLorentzDrudeEpsilon('Au', lambdaUm);
    [nValue, kValue] = epsilonToNk(epsilonValue);
elseif ~isempty(strfind(lowerName, 'ag '))
    epsilonValue = rakicLorentzDrudeEpsilon('Ag', lambdaUm);
    [nValue, kValue] = epsilonToNk(epsilonValue);
elseif ~isempty(strfind(lowerName, 'cr '))
    epsilonValue = rakicLorentzDrudeEpsilon('Cr', lambdaUm);
    [nValue, kValue] = epsilonToNk(epsilonValue);
elseif ~isempty(strfind(lowerName, 'mgo'))
    lambda2 = lambdaUm .^ 2;
    n2 = 1 ...
        + 0.48755108 * lambda2 ./ (lambda2 - 0.04338408 ^ 2) ...
        + 0.39875031 * lambda2 ./ (lambda2 - 0.09461442 ^ 2) ...
        + 2.3120353 * lambda2 ./ (lambda2 - 23.793604 ^ 2);
    nValue = sqrt(real(n2));
    kValue = zeros(size(lambdaUm));
elseif ~isempty(strfind(lowerName, 'bk7'))
    lambda2 = lambdaUm .^ 2;
    n2 = 1 ...
        + 1.03961212 * lambda2 ./ (lambda2 - 0.00600069867) ...
        + 0.231792344 * lambda2 ./ (lambda2 - 0.0200179144) ...
        + 1.01046945 * lambda2 ./ (lambda2 - 103.560653);
    nValue = sqrt(real(n2));
    kValue = zeros(size(lambdaUm));
elseif ~isempty(strfind(lowerName, 'sio2')) || ~isempty(strfind(lowerName, '石英'))
    lambda2 = lambdaUm .^ 2;
    n2 = 1 ...
        + 0.6961663 * lambda2 ./ (lambda2 - 0.0684043 ^ 2) ...
        + 0.4079426 * lambda2 ./ (lambda2 - 0.1162414 ^ 2) ...
        + 0.8974794 * lambda2 ./ (lambda2 - 9.896161 ^ 2);
    nValue = sqrt(real(n2));
    kValue = zeros(size(lambdaUm));
elseif ~isempty(strfind(lowerName, 'air')) || ~isempty(strfind(lowerName, '空气'))
    nValue = ones(size(lambdaUm));
    kValue = zeros(size(lambdaUm));
else
    error('未识别的数据库材料：%s', materialName);
end
end

function epsilonValue = rakicLorentzDrudeEpsilon(materialId, lambdaUm)
params = rakicLorentzDrudeParameters(materialId);
omegaEv = 1.2398419843320026 ./ lambdaUm;

epsilonValue = params.eps_inf + zeros(size(omegaEv));
epsilonValue = epsilonValue - (params.f0 * params.omega_p ^ 2) ./ ...
    (omegaEv .* (omegaEv + 1i * params.gamma0));

for idx = 1:numel(params.fj)
    numerator = params.fj(idx) * params.omega_p ^ 2;
    denominator = params.omega_j(idx) ^ 2 - omegaEv .^ 2 - 1i * params.gamma_j(idx) .* omegaEv;
    epsilonValue = epsilonValue + numerator ./ denominator;
end
end

function params = rakicLorentzDrudeParameters(materialId)
switch upper(materialId)
    case 'AL'
        params = struct( ...
            'eps_inf', 1.065, ...
            'omega_p', 14.98, ...
            'f0', 0.523, ...
            'gamma0', 0.047, ...
            'fj', [0.227, 0.050, 0.166, 0.030, 4.334], ...
            'gamma_j', [0.333, 0.312, 1.351, 3.382, 1.313], ...
            'omega_j', [0.162, 1.544, 1.808, 3.473, 8.216]);
    case 'AU'
        params = struct( ...
            'eps_inf', 1.53, ...
            'omega_p', 9.03, ...
            'f0', 0.760, ...
            'gamma0', 0.053, ...
            'fj', [0.024, 0.010, 0.071, 0.601, 4.384], ...
            'gamma_j', [0.241, 0.345, 0.870, 2.494, 2.214], ...
            'omega_j', [0.415, 0.830, 2.969, 4.304, 13.32]);
    case 'AG'
        params = struct( ...
            'eps_inf', 5.45, ...
            'omega_p', 9.01, ...
            'f0', 0.845, ...
            'gamma0', 0.048, ...
            'fj', [0.065, 0.124, 0.011, 0.840, 5.646], ...
            'gamma_j', [3.886, 0.452, 0.065, 0.916, 2.419], ...
            'omega_j', [0.816, 4.481, 8.185, 9.083, 20.29]);
    case 'CR'
        params = struct( ...
            'eps_inf', 1.0, ...
            'omega_p', 10.75, ...
            'f0', 0.168, ...
            'gamma0', 0.047, ...
            'fj', [0.151, 0.150, 1.149, 0.825, 0.179], ...
            'gamma_j', [3.175, 1.305, 2.676, 1.335, 1.0], ...
            'omega_j', [0.121, 0.543, 1.97, 8.775, 11.18]);
    otherwise
        error('未支持的 Rakic 材料：%s', materialId);
end
end

function [nValue, kValue] = epsilonToNk(epsilonValue)
absEps = abs(epsilonValue);
nValue = sqrt(max(0, (absEps + real(epsilonValue)) / 2));
kValue = sqrt(max(0, (absEps - real(epsilonValue)) / 2));
end

function result = attachReferenceComparison(params, result)
result.reference = struct('loaded', false);
if isPlaceholderItem(params.reference_file)
    return;
end

refPath = resolveWorkspaceFile(params.reference_file);
refData = loadReferenceEfficiencyData(refPath);
result.reference = refData;
result.reference.loaded = true;

if isfield(result.by_polarization, 'te') && ~isempty(refData.te_lambda)
    result.reference.te_main_compare = comparePolarizationCurve( ...
        refData.te_lambda, refData.te_main_curve, result.lambda, result.by_polarization.te.eta_main);
    result.reference.te_total_compare = comparePolarizationCurve( ...
        refData.te_lambda, refData.te_total_curve, result.lambda, result.by_polarization.te.total_reflectance);
end
if isfield(result.by_polarization, 'tm') && ~isempty(refData.tm_lambda)
    result.reference.tm_main_compare = comparePolarizationCurve( ...
        refData.tm_lambda, refData.tm_main_curve, result.lambda, result.by_polarization.tm.eta_main);
    result.reference.tm_total_compare = comparePolarizationCurve( ...
        refData.tm_lambda, refData.tm_total_curve, result.lambda, result.by_polarization.tm.total_reflectance);
end
end

function refData = loadReferenceEfficiencyData(filePath)
raw = readcell(filePath);
if size(raw, 2) < 6
    error('参考文件格式不正确：至少需要 6 列。');
end

teMain = cellColumnToNumeric(raw(:, 1));
teLambdaNm = cellColumnToNumeric(raw(:, 2));
teTotal = cellColumnToNumeric(raw(:, 3));
tmMain = cellColumnToNumeric(raw(:, 4));
tmLambdaNm = cellColumnToNumeric(raw(:, 5));
tmTotal = cellColumnToNumeric(raw(:, 6));

[teLambda, teMain, teTotal] = parseReferenceTriple(teLambdaNm, teMain, teTotal);
[tmLambda, tmMain, tmTotal] = parseReferenceTriple(tmLambdaNm, tmMain, tmTotal);

refData = struct();
refData.file = filePath;
refData.te_lambda = teLambda;
refData.te_main_curve = teMain;
refData.te_total_curve = teTotal;
refData.tm_lambda = tmLambda;
refData.tm_main_curve = tmMain;
refData.tm_total_curve = tmTotal;
end

function [lambdaUm, etaMain, etaTotal] = parseReferenceTriple(lambdaNm, etaMain, etaTotal)
validMask = isfinite(lambdaNm) & isfinite(etaMain) & isfinite(etaTotal);
lambdaUm = lambdaNm(validMask) * 1.0e-3;
etaMain = etaMain(validMask);
etaTotal = etaTotal(validMask);

if isempty(lambdaUm)
    return;
end

if max(etaMain) > 1.5
    etaMain = etaMain / 100;
end
if max(etaTotal) > 1.5
    etaTotal = etaTotal / 100;
end

[lambdaUm, sortIdx] = sort(lambdaUm(:));
etaMain = etaMain(sortIdx);
etaTotal = etaTotal(sortIdx);
end

function numericColumn = cellColumnToNumeric(columnData)
if isnumeric(columnData)
    numericColumn = columnData(:);
    return;
end

numericColumn = nan(numel(columnData), 1);
for idx = 1:numel(columnData)
    item = columnData{idx};
    if isnumeric(item) && isscalar(item)
        numericColumn(idx) = item;
    elseif ischar(item) || isstring(item)
        numericColumn(idx) = str2double(item);
    else
        numericColumn(idx) = nan;
    end
end
end

function comparison = comparePolarizationCurve(refLambda, refEta, simLambda, simEta)
simInterp = interp1(simLambda, simEta, refLambda, 'pchip', 'extrap');
diffValue = simInterp(:) - refEta(:);
comparison = struct();
comparison.rmse = sqrt(mean(diffValue .^ 2));
comparison.max_abs = max(abs(diffValue));
comparison.ref_peak_lambda = refLambda(nearestIndex(refEta, max(refEta)));
comparison.sim_peak_lambda = refLambda(nearestIndex(simInterp, max(simInterp)));
comparison.peak_shift_nm = 1000 * (comparison.sim_peak_lambda - comparison.ref_peak_lambda);
end

function lineText = referenceStatusLine(reference)
parts = {};
if isfield(reference, 'te_main_compare')
    parts{end + 1} = sprintf('TE主级次 RMSE %.2f%%', 100 * reference.te_main_compare.rmse);
end
if isfield(reference, 'tm_main_compare')
    parts{end + 1} = sprintf('TM主级次 RMSE %.2f%%', 100 * reference.tm_main_compare.rmse);
end
lineText = strjoin(parts, ' | ');
end

function plotResult(ax, params, result)
cla(ax);
styleAxes(ax);
hold(ax, 'on');

lambda = result.lambda;
mainColor = [0.00, 0.29, 0.54];
teColor = [0.00, 0.45, 0.74];
tmColor = [0.85, 0.33, 0.10];
refColor = [0.22, 0.22, 0.22];

if strcmpi(params.polarization, 'Unpolarized')
    plot(ax, lambda, 100 * result.by_polarization.te.eta_main, '--', ...
        'Color', teColor, 'LineWidth', 1.3, 'DisplayName', 'TE');
    plot(ax, lambda, 100 * result.by_polarization.tm.eta_main, '-.', ...
        'Color', tmColor, 'LineWidth', 1.3, 'DisplayName', 'TM');
    plot(ax, lambda, 100 * result.eta_main, '-', ...
        'Color', mainColor, 'LineWidth', 2.4, 'DisplayName', '非偏振平均');
else
    plot(ax, lambda, 100 * result.eta_main, '-', ...
        'Color', mainColor, 'LineWidth', 2.4, 'DisplayName', params.polarization_label);
end

plot(ax, result.peak_wavelength, 100 * result.peak_efficiency, 'o', ...
    'MarkerFaceColor', [0.93, 0.25, 0.13], ...
    'MarkerEdgeColor', [0.20, 0.20, 0.20], ...
    'MarkerSize', 7, ...
    'HandleVisibility', 'off');

anomalies = rayleighAnomalies(params);
for idx = 1:size(anomalies, 1)
    xline(ax, anomalies(idx, 2), ':', ...
        'Color', [0.75, 0.75, 0.75], ...
        'LineWidth', 1.0, ...
        'HandleVisibility', 'off');
end

if isfield(result, 'reference') && result.reference.loaded
    if strcmpi(params.polarization, 'TE') && ~isempty(result.reference.te_lambda)
        scatter(ax, result.reference.te_lambda, 100 * result.reference.te_main_curve, 20, ...
            'MarkerEdgeColor', refColor, 'DisplayName', '参考 TE 主级次');
    elseif strcmpi(params.polarization, 'TM') && ~isempty(result.reference.tm_lambda)
        scatter(ax, result.reference.tm_lambda, 100 * result.reference.tm_main_curve, 20, ...
            'MarkerEdgeColor', refColor, 'DisplayName', '参考 TM 主级次');
    elseif strcmpi(params.polarization, 'Unpolarized')
        if ~isempty(result.reference.te_lambda)
            scatter(ax, result.reference.te_lambda, 100 * result.reference.te_main_curve, 18, ...
                'Marker', 'o', 'MarkerEdgeColor', teColor, ...
                'DisplayName', '参考 TE 主级次');
        end
        if ~isempty(result.reference.tm_lambda)
            scatter(ax, result.reference.tm_lambda, 100 * result.reference.tm_main_curve, 18, ...
                'Marker', 'square', 'MarkerEdgeColor', tmColor, ...
                'DisplayName', '参考 TM 主级次');
        end
    end
end

xlabel(ax, '波长 (um)', 'FontName', 'Microsoft YaHei UI', 'FontSize', 18);
ylabel(ax, sprintf('m = %d 级反射效率 (%%)', params.blaze_order), ...
    'FontName', 'Microsoft YaHei UI', 'FontSize', 18);
title(ax, sprintf('反射式闪耀光栅 RCWA | %s', params.polarization_label), ...
    'FontName', 'Microsoft YaHei UI', ...
    'FontSize', 18, ...
    'FontWeight', 'bold');

xlim(ax, [lambda(1), lambda(end)]);
[yMin, yMax] = autoYAxisLimits(result, params);
ylim(ax, [yMin, yMax]);

legend(ax, 'Location', 'best', 'Box', 'off', 'FontName', 'Microsoft YaHei UI');
hold(ax, 'off');
end

function plotConvergenceStudy(ax, params, studies)
cla(ax);
styleAxes(ax);
hold(ax, 'on');

studyCount = numel(studies);
colorMap = lines(max(3, studyCount));
allY = [];
for idx = 1:studyCount
    lineWidth = 1.4;
    if studies(idx).n_layers == params.n_layers && studies(idx).n_harmonics == params.n_harmonics
        lineWidth = 2.6;
    end

    plot(ax, studies(idx).result.lambda, 100 * studies(idx).result.eta_main, '-', ...
        'Color', colorMap(idx, :), ...
        'LineWidth', lineWidth, ...
        'DisplayName', sprintf('L%d / H%d', studies(idx).n_layers, studies(idx).n_harmonics));
    allY = [allY; 100 * studies(idx).result.eta_main(:)]; %#ok<AGROW>
end

reference = studies(1).result.reference;
if isfield(reference, 'loaded') && reference.loaded
    if strcmpi(params.polarization, 'TE') && ~isempty(reference.te_lambda)
        scatter(ax, reference.te_lambda, 100 * reference.te_main_curve, 18, ...
            'MarkerEdgeColor', [0.20, 0.20, 0.20], 'DisplayName', '参考 TE');
        allY = [allY; 100 * reference.te_main_curve(:)]; %#ok<AGROW>
    elseif strcmpi(params.polarization, 'TM') && ~isempty(reference.tm_lambda)
        scatter(ax, reference.tm_lambda, 100 * reference.tm_main_curve, 18, ...
            'MarkerEdgeColor', [0.20, 0.20, 0.20], 'DisplayName', '参考 TM');
        allY = [allY; 100 * reference.tm_main_curve(:)]; %#ok<AGROW>
    elseif strcmpi(params.polarization, 'Unpolarized')
        if ~isempty(reference.te_lambda)
            scatter(ax, reference.te_lambda, 100 * reference.te_main_curve, 16, ...
                'Marker', 'o', 'MarkerEdgeColor', [0.00, 0.45, 0.74], 'DisplayName', '参考 TE');
            allY = [allY; 100 * reference.te_main_curve(:)]; %#ok<AGROW>
        end
        if ~isempty(reference.tm_lambda)
            scatter(ax, reference.tm_lambda, 100 * reference.tm_main_curve, 16, ...
                'Marker', 'square', 'MarkerEdgeColor', [0.85, 0.33, 0.10], 'DisplayName', '参考 TM');
            allY = [allY; 100 * reference.tm_main_curve(:)]; %#ok<AGROW>
        end
    end
end

anomalies = rayleighAnomalies(params);
for idx = 1:size(anomalies, 1)
    xline(ax, anomalies(idx, 2), ':', ...
        'Color', [0.75, 0.75, 0.75], ...
        'LineWidth', 1.0, ...
        'HandleVisibility', 'off');
end

xlabel(ax, '波长 (um)', 'FontName', 'Microsoft YaHei UI', 'FontSize', 18);
ylabel(ax, sprintf('m = %d 级反射效率 (%%)', params.blaze_order), ...
    'FontName', 'Microsoft YaHei UI', 'FontSize', 18);
title(ax, 'RCWA 收敛测试', ...
    'FontName', 'Microsoft YaHei UI', 'FontSize', 18, 'FontWeight', 'bold');

xlim(ax, [studies(1).result.lambda(1), studies(1).result.lambda(end)]);
allY = allY(isfinite(allY));
if isempty(allY)
    ylim(ax, [0, 100]);
else
    yLow = min(allY);
    yHigh = max(allY);
    span = max(2, yHigh - yLow);
    ylim(ax, [max(0, yLow - 0.12 * span), min(100, yHigh + 0.12 * span)]);
end

legend(ax, 'Location', 'best', 'Box', 'off', 'FontName', 'Microsoft YaHei UI');
hold(ax, 'off');
end

function lines = convergenceSummaryLines(studies, params)
lines = {sprintf('已完成 %d 组收敛组合。', numel(studies))};
baseIdx = find([studies.n_layers] == params.n_layers & [studies.n_harmonics] == params.n_harmonics, 1, 'first');
if ~isempty(baseIdx)
    baseResult = studies(baseIdx).result;
    lines{end + 1, 1} = sprintf( ...
        '当前输入 L=%d / H=%d：峰值 %.2f%% @ %.4f um。', ...
        studies(baseIdx).n_layers, studies(baseIdx).n_harmonics, ...
        100 * baseResult.peak_efficiency, baseResult.peak_wavelength);
end

scores = zeros(numel(studies), 1);
for idx = 1:numel(studies)
    if isfield(studies(idx).result, 'reference') && studies(idx).result.reference.loaded
        score = 0;
        if isfield(studies(idx).result.reference, 'te_main_compare')
            score = score + studies(idx).result.reference.te_main_compare.rmse;
        end
        if isfield(studies(idx).result.reference, 'tm_main_compare')
            score = score + studies(idx).result.reference.tm_main_compare.rmse;
        end
        scores(idx) = score;
    else
        scores(idx) = abs(studies(idx).result.max_passivity_excess) ...
            + abs(studies(idx).result.peak_efficiency - studies(baseIdx).result.peak_efficiency);
    end
end

[~, bestIdx] = min(scores);
bestStudy = studies(bestIdx);
bestLine = sprintf('建议关注 L=%d / H=%d。', bestStudy.n_layers, bestStudy.n_harmonics);
if isfield(bestStudy.result, 'reference') && bestStudy.result.reference.loaded
    if isfield(bestStudy.result.reference, 'te_main_compare')
        bestLine = [bestLine, sprintf(' TE主级次RMSE %.2f%%。', ...
            100 * bestStudy.result.reference.te_main_compare.rmse)];
    end
    if isfield(bestStudy.result.reference, 'tm_main_compare')
        bestLine = [bestLine, sprintf(' TM主级次RMSE %.2f%%。', ...
            100 * bestStudy.result.reference.tm_main_compare.rmse)];
    end
else
    bestLine = [bestLine, sprintf(' 峰值效率 %.2f%%。', 100 * bestStudy.result.peak_efficiency)];
end
lines{end + 1, 1} = bestLine;

for idx = 1:min(4, numel(studies))
    study = studies(idx);
    lines{end + 1, 1} = sprintf( ...
        'L=%d / H=%d：峰值 %.2f%%，max excess %.2e。', ...
        study.n_layers, study.n_harmonics, ...
        100 * study.result.peak_efficiency, study.result.max_passivity_excess);
end
end

function [yMin, yMax] = autoYAxisLimits(result, params)
yValues = 100 * result.eta_main(:);
if strcmpi(params.polarization, 'Unpolarized')
    yValues = [yValues; ...
        100 * result.by_polarization.te.eta_main(:); ...
        100 * result.by_polarization.tm.eta_main(:)];
end

if isfield(result, 'reference') && result.reference.loaded
    if strcmpi(params.polarization, 'TE') && ~isempty(result.reference.te_main_curve)
        yValues = [yValues; 100 * result.reference.te_main_curve(:)];
    elseif strcmpi(params.polarization, 'TM') && ~isempty(result.reference.tm_main_curve)
        yValues = [yValues; 100 * result.reference.tm_main_curve(:)];
    else
        if ~isempty(result.reference.te_main_curve)
            yValues = [yValues; 100 * result.reference.te_main_curve(:)];
        end
        if ~isempty(result.reference.tm_main_curve)
            yValues = [yValues; 100 * result.reference.tm_main_curve(:)];
        end
    end
end

yValues = yValues(isfinite(yValues));
if isempty(yValues)
    yMin = 0;
    yMax = 100;
    return;
end

yLower = min(yValues);
yUpper = max(yValues);
span = max(2, yUpper - yLower);
yMin = max(0, yLower - 0.12 * span);
yMax = min(100, yUpper + 0.12 * span);
if yMax - yMin < 5
    yMax = min(100, yMin + 5);
end
end

function updateSummary(app, params, result)
try
    [thetaB, thetaD, grooveDepth] = blazeGeometry(params.lambda_c, params.grating_period, ...
        params.blaze_order, deg2rad(params.theta_i_deg));
    app.thetaBLabel.Text = sprintf('%.4f deg', rad2deg(thetaB));
    app.thetaDLabel.Text = sprintf('%.4f deg', rad2deg(thetaD));
    app.depthLabel.Text = sprintf('%.6f um', grooveDepth);
    app.orderLabel.Text = sprintf('m = %d', params.blaze_order);
    if isfield(app, 'periodInfo')
        app.periodInfo.Text = sprintf('%.6f um', params.grating_period);
    end
catch
    app.thetaBLabel.Text = '-';
    app.thetaDLabel.Text = '-';
    app.depthLabel.Text = '-';
    app.orderLabel.Text = sprintf('m = %d', params.blaze_order);
end

if isempty(result)
    app.peakEtaLabel.Text = '-';
    app.peakLambdaLabel.Text = '-';
    app.energyLabel.Text = '-';
    app.resultNote.Value = normalizeTextValue({ ...
        '右侧将显示主闪耀级次的反射效率曲线。', ...
        '当前支持：数据库材料 / 本地 CSV 材料 / 自定义常数 n,k。', ...
        '当前模型：保形镀层 blaze 结构，膜厚按斜面法向输入。'});
    return;
end

app.peakEtaLabel.Text = sprintf('%.3f %%', 100 * result.peak_efficiency);
app.peakLambdaLabel.Text = sprintf('%.4f um', result.peak_wavelength);
app.energyLabel.Text = sprintf('R %.2f%% | 底部 %.2f%% | 损耗 %.2f%%', ...
    100 * result.total_reflectance(result.center_index), ...
    100 * result.bottom_flux(result.center_index), ...
    100 * result.absorption_loss(result.center_index));

resultLines = { ...
    sprintf('镀层：%s', params.coating_label), ...
    sprintf('基底：%s', params.substrate_label), ...
    sprintf('保形膜厚 %.4f um (法向)，竖直等效 %.4f um。', ...
    result.coating_normal_thickness, result.coating_vertical_thickness), ...
    '牙顶/牙谷圆角已按保形膜厚自动生成。', ...
    sprintf('lambda_c 处 R=%.2f%%，底部通量=%.3f%%，损耗=%.2f%%。', ...
    100 * result.total_reflectance(result.center_index), ...
    100 * result.bottom_flux(result.center_index), ...
    100 * result.absorption_loss(result.center_index)), ...
    sprintf('max passivity excess = %.3e', result.max_passivity_excess), ...
    formatRayleighNote(rayleighAnomalies(params))};
resultLines = resultLines(:);

if isfield(result, 'reference') && result.reference.loaded
    refLines = formatReferenceNote(result.reference);
    resultLines = [resultLines; refLines(:)];
end

app.resultNote.Value = normalizeTextValue(resultLines);
end

function lineText = formatRayleighNote(anomalies)
if isempty(anomalies)
    lineText = '扫描区间内未检测到顶端介质的 Rayleigh 异常点。';
    return;
end

maxShow = min(3, size(anomalies, 1));
parts = cell(maxShow, 1);
for idx = 1:maxShow
    parts{idx} = sprintf('m=%d @ %.4f um', anomalies(idx, 1), anomalies(idx, 2));
end
lineText = ['Rayleigh 异常：' strjoin(parts, '，')];
end

function lines = formatReferenceNote(reference)
lines = {'已加载参考效率曲线。'};
if isfield(reference, 'te_main_compare')
    lines{end + 1, 1} = sprintf( ...
        'TE 主级次 RMSE %.2f%%，总效率 RMSE %.2f%%。', ...
        100 * reference.te_main_compare.rmse, 100 * reference.te_total_compare.rmse);
end
if isfield(reference, 'tm_main_compare')
    lines{end + 1, 1} = sprintf( ...
        'TM 主级次 RMSE %.2f%%，总效率 RMSE %.2f%%。', ...
        100 * reference.tm_main_compare.rmse, 100 * reference.tm_total_compare.rmse);
end
end

function value = normalizeTextValue(lines)
if ischar(lines)
    value = {lines};
    return;
end

if isstring(lines)
    cellLines = cellstr(lines(:));
elseif iscell(lines)
    cellLines = cell(numel(lines), 1);
    for idx = 1:numel(lines)
        item = lines{idx};
        if isstring(item)
            item = char(item);
        elseif ~ischar(item)
            item = char(string(item));
        end
        cellLines{idx, 1} = item;
    end
else
    cellLines = cellstr(string(lines(:)));
end

if isempty(cellLines)
    value = {''};
else
    value = cellLines;
end
end

function setStatus(app, lines)
app.status.Value = normalizeTextValue(lines);
drawnow limitrate;
end
