# Schematic SDK

面向 Python 和未来 Agent 的嘉立创 EDA 专业版原理图执行器。本仓库当前实现一个独立于 EDA 的对象状态、持久化稳定身份、基础布局和**真实嘉立创 EDA Source API** 适配器。没有接入 LLM。

## 已在本机确认的事实

- 本机桌面客户端：嘉立创 EDA Pro **4.1.128**，可执行文件为 `C:/Program Files/lceda-pro/lceda-pro.exe`；环境是半离线模式。
- 使用安装版的 `--help`、`doc api` 和实际调用验证 CLI 与 API，不按旧版参数推断。
- 工程创建、C 编号器件查询、原理图 Source `add` / `get` / `update`、落盘屏障以及 DRC 均有本机 API 签名记录。
- 已在隔离的 EDA 示例工程放置 0603 电阻，将 `R901` 更新为 `R902`，并回读确认器件 Unique ID、符号绑定、位置和引脚未变化。
- EDA 工程改动经官方 Source API 写入；`.eprj3` 双向同步下不得由外部程序并发写编辑器源文件。只读解析 `.esch2` 用来建立工程对象快照。

官方 CLI 工作流以安装版输出为准，参考[嘉立创 EDA 面向 AI 的 CLI 指南](https://prodocs.lceda.cn/docs/cli-for-ai.md)。布局规则研究参考[嘉立创原理图规则 Skill](https://github.com/staystrongluo-eng/lceda-layout-skill/blob/main/skills/lceda-sch-rules/SKILL.md)。

## 快速开始

要求 Windows 和嘉立创 EDA 专业版桌面客户端；SDK 后端已实测 4.1.128.eafc08c8。使用 Python SDK 需要 Python 3.11 或更高版本，独立 EXE 不需要另装 Python。

```powershell
uv sync --extra build
uv run python -m unittest discover -s tests -v
```

在 EDA 中打开已有文件夹式 `.eprj3` 工程。使用 `lceda-pro session list` 获取会话 ID；下面假设 `$session` 已指向目标工程的会话，`schematic` 已安装或替换为 `uv run schematic`：

```powershell
$project = 'C:/Users/me/Documents/LCEDA-Pro/projects/Board/Board.eprj3'
schematic inspect $project --session $session
schematic validate $project --page 'Power/P1' --session $session
schematic diff $project --session $session
schematic renumber $project --order coordinate --session $session
schematic renumber $project --order coordinate --session $session --apply
```

API 操作会优先复用当前已打开目标工程的 EDA 会话（按工程 UUID 自动识别，也可传 `--session`）；没有匹配会话时 CLI 会按官方 `open` 命令尝试打开工程。仅 SDK 自己创建的会话会在结束时关闭。SDK 把映射表、回滚记录和 Base 快照保存到项目目录中的 `.schematic-sdk.json`；不会把这些内部元数据混进原理图图纸。

```python
from schematic import Project, decoupling_bank

with Project.open("C:/Users/me/Documents/LCEDA-Pro/projects/Board/Board.eprj3") as project:
    power = project.sch("Power/P1")
    regulator = project.component("U1")
    project.grid(power, major=10, minor=5, snap=True)

    with project.transaction() as edit:
        edit.rename("#4", "U8")
        edit.move("#4", dx=20, dy=10)

    project.snapshot()
```

`Project.add("C21190", page=power, at=(300, 200), key="input-resistor")` 会从 EDA 器件库解析立创编号，通过 Source API 放置，写入持久化 SDK 身份属性并回读。同一图页、同一 `key` 重试原请求时，即使器件随后被改号或移动，仍返回同一个对象。商城 C 编号、EDA 位号、EDA Unique ID、原生 UUID 和 SDK 对象 ID 各自独立。

## 位号和对象身份

- 一张图纸内通过预检后批量重新编号；编号规则支持图纸作用域、坐标顺序、模块顺序、页顺序、器件类型、用户排序键、前缀、起点、步长和锁定位号。
- 同图纸目标冲突会在写入前拒绝。交换位号用暂存位号两阶段更新，并以 Source `update` 写入；失败时恢复已捕获的原位号和坐标。
- `#N` 短 ID、语义别名及 UUID 都指向同一个持久化 ID。改位号不会改 Python `Component` 的 `id`。
- SDK 放置器件时把稳定 ID 存入自定义 `Schematic SDK ID` 属性。若原生对象 ID 改变，优先按标记恢复，再按同一原生 ID + EDA Unique ID、EDA Unique ID、已记录的器件特征及连接拓扑恢复；无法唯一判断则抛出冲突，不猜测映射。
- 手工位号修改会由 `refresh()` 读回，作为相同稳定对象的 `ref` 属性更新。

## 当前 API 覆盖面

已实现可运行的工程打开/创建、工程和图页快照、稳定对象图、别名、可重试幂等器件放置、pin Source 几何、正交导线、位号重排/锁定/事务、简单相对布局、批量行列布局、模块、若干只布局不新建连接的 Pattern、DRC 调用、SVG/PNG 导出、Base/Current/Desired 三方字典合并和 Patch 预检/校验。`tests/` 覆盖身份、编号、合并、记录格式、网表与布局约束；`tools/smoke_eda.py` 对临时工程做真实 EDA 端到端测试。

- `project.resolve_device(lcsc)` 返回实际库器件的属性、符号包围盒和引脚坐标。`page.add_centered(lcsc, center=(x, y), ...)` 以旋转/镜像后的符号包围盒中心放置。直接对齐引脚的电路应使用引脚坐标。
- `decoupling_bank(caps, at=(x, y), pitch=50)` 将电容原点按固定节距排在一行，行中心为 `(x, y)`；可传入 `Layout.component()` 生成的规划对象，在写入 EDA 前确定位置。已有器件也可继续使用 `below=reference`。Pattern 只放置器件，供电和接地母线用 `trace_connected()` 绘制。
- `page.highlight_nets("SDA", "SCL", select=True)` 在嘉立创原理图画布上按网络名触发原生交叉探针；返回值表示编辑器是否接受请求。
- `page.trace(pin_or_xy, ..., net="SIG")` 按所给顶点绘制正交折线，网络名可省略。`page.trace_connected(trunk, branch1, branch2, ...)` 把多条折线一次写入同一个导线组；每个 T 点须为相接折线的显式顶点。对连续公共母线，省略支路网名，在组内一个网格对齐的端点放置唯一 `Ground` 地符号即可把整组命名为 `GND`。`page.bus(..., net="GND")` 仍可用于每段都需要显式网名的场合。
- `page.add_net_flag("GND", at=(x, y))` 创建 Ground 地符号；对 `VCC` 使用 `page.add_net_flag("VCC", at=(x, y), kind="Power")` 创建电源符号。两者均返回含原生图元 ID 和真实连接引脚坐标的映射；`page.add_text("...", at=(x, y))` 添加说明文字。
- `page.add_rectangle(at=(x, y), width=w, height=h)` 在指定左下角创建可编辑的原理图矩形；可与 `project.module(...)`、标题文本配合划分电路。`component.pin("NC").set_no_connect()` 设置原生引脚未连接标记，传 `False` 可清除。
- `project.plan_layout(parts, center=(x, y), scale_x=0.75, scale_y=0.70)` 根据真实符号包围盒和网格压缩初始排布。`parts` 以位号为键，值含 `lcsc`、`at`，以及可选的 `rotation`、`mirror`。若包围盒重叠会放松目标比例，返回前后边界及最终坐标；把最终坐标交给 `page.add(...)` 后再布线。
- `page.label(pin, "EN")` 在引脚连接点放置原生网络标签；也可通过 `page.trace(pin, end, net="EN")` 画带标签的短引线。`page.ground(pin)` 在局部引线末端放置向下的原生地符号，净距不足可显式指定折点 `via=[...]`。分散的同名标签及 GND 符号由实际 EDA 网表核对。
- `page.netlist()` 激活目标图页并读取 EDA 的 JLCEDA 网表；`components` 是 `{位号: {引脚号: 网名或 None}}`，`nets` 是 `{网名: {(位号, 引脚号), ...}}`。`page.verify_netlist(expected, unnamed={"LED_A": [("R2", 2), ("LED1", 1)]})` 对整份网表做精确比较；`expected` 列出各命名网络的引脚，`unnamed` 可选，以仅用于报告的别名指代未标注网络，按完整引脚集合匹配并记录 EDA 实际网名。电气核对与几何 `.pins` 回读相互独立。
- `page.render(path="preview.png", format="png", width=3000, region={...})` 可设置 PNG 宽度和裁剪范围，省略 `region` 导出完整图纸。工程预览仍由 EDA 渲染。

`pyproject.toml` 提供 `schematic run / inspect / validate / diff / apply / renumber / render / snapshot / undo / redo / serve stdio` 入口。`serve stdio` 将请求转发给嘉立创官方 MCP，而不是伪造 MCP 工具。

可用 `snapshot` 建立 Base，然后从 `inspect --ir` 导出 JSON，复制一份为 Desired，只修改所需器件的 `data.ref` 或 `geometry` 中的 `x/y/rotation/mirror`。`diff $project --desired desired.json` 输出补丁，`apply $project patch.json` 应用。使用 PowerShell 7 重定向 JSON 文件；应用前会拒绝过期版本和不支持的字段。

## 安全与边界

Python 脚本可以调用本机文件和网络。当前 SDK **不把独立 Python 进程宣称为操作系统沙箱**。`run` 要求明确传入 `--trusted`；未配置 Windows AppContainer 时不执行不可信代码。此版本 CLI 目前支持器件位号、位置/旋转和新器件/导线的最小闭环；任意 Circuit IR 属性/拓扑 Patch 自动落盘、人工新建物体的全自动 UUID 拓扑重建、历史/撤销跨项目回滚、视觉避障、多页端口和高级 Pattern 仍由 adapter 限制显式拒绝。JLCEDA GUI、导线和布局几何有各自的稳定接入边界，DRC 最终结果仍以编辑器回读为准。

所有导线写入应使用 `SCH_SourcePin.getGeometry()` 返回的原始引脚坐标；嘉立创 Source wire API 不吸附，正交线的端点必须精确重合。跨线连接方式以本机 `doc api` 的规则为准。

## 测试与 Windows EXE

```powershell
uv run python -m unittest discover -s tests -v
powershell -ExecutionPolicy Bypass -File .\build.ps1
dist/schematic.exe --help
```

运行 `uv run python -m tools.smoke_eda` 可从官方工程模板创建一个独立的临时验证工程，产出保留在 EDA 本地工程目录，并自动关闭测试会话。单元测试不需要打开 EDA。

四路 LED 端到端用例见 [`tools/draw_test01.py`](tools/draw_test01.py) 与 [`drawing_prompt.md`](drawing_prompt.md)。首次运行 `uv run python -m tools.draw_test01` 生成 `artifacts/test-01/`；再次运行请以 `--output` 指定一个新目录。脚本从真实库选择四种 LED，回读网表、检查布局/DRC、导出高清图并打包 `.eprj3` 文件夹工程。

十项用例与验收标准见 [`doc/TEST_PLAN.md`](doc/TEST_PLAN.md)。Test 02 的 LDO 用例可用 `uv run python -m tools.draw_test02 --output artifacts/test-02-rerun` 运行；`--output` 需指定空目录或新目录。

测试计划和绘图记录中链接的 `artifacts/` 是本地生成的 EDA 工程、预览及报告，不随 SDK 源码提交。

### 基于符号几何的布局规划

`page.layout(grid=5)`（也可从 `project.layout(page)` 或高层 `sch.layout()` 进入）默认以图页中心为原点。`layout.component(ref, lcsc, rotation=..., visual_text=...)` 查库读取真实符号和引脚几何，`visual_text` 为新增文字留出估算空间。使用 `baseline(..., through=...)` 或 `below` / `above` 等建立随来源几何变化的参考线；`align()` 在调用时对齐，移动基准来源后需要重新调用来应用新基准。

`group(..., direction="horizontal" | "vertical", gap=...)` 和 `branch(start=..., components=..., end=..., ...)` 支持任意数量及嵌套成员。`cross_anchors` 对齐各成员的连接轴，`connections` 和 `wire_gap` 约束相邻引脚的最短连接段。外部默认平移整组，`align_y(..., on_grid=True)` 保留刚性并将原点约束到网格。`lane()` / `allocate_lanes()` 按视觉边缘排通道，可平衡围绕核心的嵌套对称对；`flank(..., on_grid=True)` 可让相邻器件复用已量得的视觉边缘净距，并把器件原点留在 EDA 网格上；`center_between()` 可在两个真实视觉边界之间居中一个组合并检查两侧净距；`ground_row()` 给出各接地点正交路径，`fit_frame()` 和 `solve()` 返回取框、几何和碰撞检查结果。布局阶段不写工程、不创建电气连接；用最终位置放置器件，再显式使用 `trace_connected()` / `ground()`，并通过 `verify_netlist()` 和 EDA 导出验证。完整示例见 [`tools/draw_test02.py`](tools/draw_test02.py)。

`page.validate_source()` 调用官方 `format validate` 检查已落盘的图页，返回错误、警告和明细；电气规则另用 `project.validate(page)` 检查。
