# ActiveTrace Lite

ActiveTrace Lite 是一个仅限本人使用的 Windows 桌面效率复盘工具。它每 5 秒采样一次当前前台窗口，记录应用进程、窗口标题，以及由用户显式安装的浏览器扩展上报的域名信息；所有数据只保存在本地 SQLite 中，用于生成可视化面板和日报导出。

## 项目定位

- 只面向个人复盘，不用于监控他人。
- 不记录任何具体按键内容。
- 不使用全局键盘记录器。
- 不偷偷读取浏览器页面内容。
- 浏览器数据只来自用户手动安装并启用的扩展。
- 首次启动必须同意“仅限本人使用”提示。

## 当前已实现

- 前台窗口采样：每 5 秒记录一次前台应用、窗口标题、进程 ID。
- 空闲与锁屏检测：无键鼠输入超过阈值、或系统进入锁屏时停止计时，避免把离开电脑的时间算成专注。
- 应用统计：按当天累计时长统计应用使用情况，并展示 Top 应用排行。
- 分类规则：同一条规则可匹配进程名、窗口标题或浏览器域名，桌面应用也能归入工作、学习、娱乐。
- 浏览器域名分类：通过本地扩展上报当前标签页域名，并按相同规则分类。
- 干扰来源：统计打断持续专注的应用或站点，以及被影响的专注时长。
- 最近 10 分钟评分：展示分数构成（有效记录、最长连续、窗口切换），并指出最值得改善的一项。
- 排除名单：命中排除规则的应用、标题或域名不会被记录。
- 本地数据库：使用 SQLite 保存前台样本、浏览器事件、设置和同意记录。
- 首页与日报视图：展示今日累计时长、主力应用、连续专注、24 小时活跃曲线、评分构成等。
- 成就系统：内置多组进度型成就，用于提示持续专注、分类覆盖、导出等行为。
- 设置页：支持数据保留周期、分类规则可视化编辑、规则测试、仅本地配对、空闲阈值与 JSON 预览。
- 浏览器配对：扩展需填入桌面端生成的配对口令，桥接接口会拒绝无口令请求。
- 系统托盘：支持打开面板、暂停统计、导出报告。
- 数据清理：支持自动清理历史数据，也支持一键删除本地数据。
- 报告导出：可导出当天的 Markdown 或 HTML 报告。
- 自动化测试：analytics、分类、数据库与空闲检测均有 pytest 覆盖。

## 技术栈

- Python 3.10+
- PySide6
- psutil
- SQLite
- Chromium 扩展（示例实现使用本地 HTTP，上报域名到桌面端）

## 目录结构

```text
G:\code\fisher
├─ activetrace_lite/          桌面端主程序
│  ├─ app.py                  启动、托盘、控制器
│  ├─ ui.py                   主界面与各页面组件
│  ├─ window_tracker.py       前台窗口采样
│  ├─ idle.py                 空闲与锁屏检测
│  ├─ browser_bridge.py       浏览器扩展本地桥接服务
│  ├─ classifier.py           进程 / 标题 / 域名分类与排除
│  ├─ analytics.py            统计、活跃度、干扰分析、报告渲染
│  ├─ database.py             SQLite 持久化
│  ├─ reports.py              报告导出
│  └─ ...
├─ browser_extension/         Chromium 示例扩展（含配对页）
├─ tests/                     pytest 测试
├─ docs/                      本地规划与设计文档
├─ main.py                    程序入口
├─ start.bat                  一键启动（双击运行）
├─ scripts\start.ps1          启动脚本：探测 Python、安装依赖、后台启动
├─ requirements.txt           Python 依赖
└─ requirements-dev.txt       开发依赖（pytest）
```

## 运行环境

- Windows 10 或更高版本
- Python 3.10 或更高版本
- 已安装 `pip`

## 快速开始

**一键启动（推荐）**：双击项目根目录的 `start.bat`。

脚本会自动完成这些事：

1. 按顺序寻找可用的 64 位 Python 3.9+：`.venv` → 环境变量 `ACTIVETRACE_PYTHON` → `py` 启动器 → PATH → 常见安装目录。
2. 检查 `PySide6` 与 `psutil`，缺失时自动执行 `pip install -r requirements.txt`。
3. 用 `pythonw.exe` 在后台启动，不弹控制台窗口，程序常驻系统托盘。
4. 启动记录写入 `%LOCALAPPDATA%\ActiveTraceLite\startup.log`，应用输出写入同目录的 `app.log` / `app.err.log`。

需要看实时输出时可前台运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start.ps1 -Console
```

也可以手动启动：

```powershell
pip install -r requirements.txt
python main.py
```

首次启动时会弹出“仅限本人使用”确认提示。

默认情况下，程序会在系统托盘中常驻，并创建本地数据目录：

```text
%LOCALAPPDATA%\ActiveTraceLite
```

其中主要文件包括：

- `activetrace_lite.db`：本地 SQLite 数据库
- `exports\`：Markdown / HTML 导出的日报文件

## 浏览器扩展安装

示例扩展位于 [browser_extension](G:/code/fisher/browser_extension)。

适用于 Chrome / Edge / 其他 Chromium 内核浏览器：

1. 打开 `chrome://extensions/` 或 `edge://extensions/`
2. 开启“开发者模式”
3. 点击“加载已解压的扩展程序”
4. 选择 `G:\code\fisher\browser_extension`
5. 打开扩展选项页，把桌面端「设置 → 采集与连接」里的配对口令粘贴进去并保存

扩展会将如下信息发送到本地桌面端：

- `domain`
- `title`
- `browser`
- `observed_at`

上报地址为：

```text
http://127.0.0.1:38941/browser-event
```

扩展会在切换标签页时上报，并每 30 秒发送一次心跳。桌面端只会在当前前台窗口是浏览器、且上报时间足够新时，才把域名关联到前台采样记录中。请求需携带配对口令，未配对的请求会被拒绝。

## 使用说明

### 首页

- 查看当前统计状态
- 查看今日总时长、最长专注、平均活跃度
- 查看 Top 应用排行

### 今日页

- 查看当天累计时长
- 查看主力应用累计时长
- 查看最长连续专注
- 查看 24 小时活跃曲线
- 查看最近 10 分钟评分及构成
- 查看干扰来源

### 周视图 / 成就 / 设置

- 周视图：汇总近 7 天的总览趋势
- 成就：查看已解锁、即将解锁、进度中成就
- 设置：编辑分类与排除规则、测试规则、设置空闲阈值与数据保留周期、复制浏览器配对口令、删除本地数据

## 配置与行为

- 默认采样周期：`5` 秒
- 默认空闲阈值：`120` 秒（无键鼠输入后停止计时）
- 默认数据保留：`30` 天
- 默认本地桥接端口：`38941`
- 配对口令首次启动自动生成，保存在本地数据库中
- 支持环境变量 `ACTIVETRACE_START_MINIMIZED=1` 以最小化方式启动

## 报告导出

当前版本支持导出“当天”报告：

- Markdown
- HTML

导出后文件会保存在：

```text
%LOCALAPPDATA%\ActiveTraceLite\exports
```

## 隐私与数据边界

- 所有数据仅保存在本机，不上传云端。
- 不记录键盘输入内容。
- 不抓取网页正文。
- 不注入浏览器，不读取浏览器历史数据库。
- 浏览器信息必须由用户主动安装的扩展提供。
- 排除名单支持应用、标题和域名，命中的内容不会被写入数据库。
- 支持一键删除本地采样数据。

如果你计划把这个工具装在别人的电脑上使用，那已经超出本项目边界，也不应该这么做。

## 当前限制

- 仅支持 Windows。
- 当前示例扩展为 Chromium 方案，Firefox 未提供扩展实现。
- 当前导出为“当日报告”，还没有单独的周报文件导出入口。
- 尚未提供安装包、开机自启配置界面和自动更新。
- 浏览器桥接使用本地 HTTP + 配对口令，尚未切换到 Native Messaging。

## 开发说明

安装依赖后直接运行：

```powershell
python main.py
```

如果你只想调试界面，不想在登录后自动弹出窗口，可以设置：

```powershell
$env:ACTIVETRACE_START_MINIMIZED="1"
python main.py
```

运行测试：

```powershell
pip install -r requirements-dev.txt
pytest
```

## 相关文件

- 桌面端入口：[main.py](G:/code/fisher/main.py)
- 主控制器：[activetrace_lite/app.py](G:/code/fisher/activetrace_lite/app.py)
- 主界面：[activetrace_lite/ui.py](G:/code/fisher/activetrace_lite/ui.py)
- 浏览器桥：[activetrace_lite/browser_bridge.py](G:/code/fisher/activetrace_lite/browser_bridge.py)
- 采样逻辑：[activetrace_lite/window_tracker.py](G:/code/fisher/activetrace_lite/window_tracker.py)
- 本地规划文档：[docs/implementation-plan.zh-CN.md](G:/code/fisher/docs/implementation-plan.zh-CN.md)
