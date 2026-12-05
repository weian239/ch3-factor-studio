# CH3 Factor Studio · 因子归因研究台

[![Tests](https://github.com/weian239/ch3-factor-studio/actions/workflows/tests.yml/badge.svg)](https://github.com/weian239/ch3-factor-studio/actions/workflows/tests.yml)

用于解释量化策略收益、比较规则改动及设计后续实验的 **Windows独立桌面软件**。从1.1.0起，图表、表格、数据导入、情景分析及AI评审全部在原生软件窗口中完成，使用Qt Widgets与QPainter；**不打开浏览器、不启动本机网页服务，也不需要WebView2或Chromium**。统计计算在本机完成，可选连接DeepSeek或其他兼容接口进行证据驱动的AI评审。

**内置数据全部为合成演示，不是真实市场、真实回测或投资业绩。** 公开仓库和发行包不包含商业行情、私人研究结果、第三方CH-3因子文件或API密钥。真实研究请导入你有权使用的策略收益与因子数据。

## 下载与运行

从 [Releases](https://github.com/weian239/ch3-factor-studio/releases) 下载 **`CH3FactorStudio-1.1.0-windows-x64.zip`**，完整解压，双击文件夹内的 **`CH3FactorStudio.exe`**。无需另装Python或浏览器；保留旁边的 `_internal` 文件夹。

启动后直接出现完整分析主窗口。上方导入数据和选择归因条件，下方切换“收益归因、策略对照、滚动暴露、风险情景、AI研究助手”。关闭软件窗口即可退出。默认运行不占用HTTP服务端口。旧1.0.0为浏览器启动器，仍保留历史发行记录；请选择1.1.0或更新版本。

![原生桌面归因界面，数据均为合成演示](docs/native-overview.png)

![原生AI研究助手，示例为本机证据诊断](docs/native-ai.png)

发行目标为Windows x64，已在Windows 11测试。该发行包未进行商业代码签名，校验值见同一Release的 `SHA256SUMS.txt`。

## 可以做什么

| 功能 | 用途 |
|---|---|
| 三种收益口径 | 策略减无风险利率、策略减基准、新版减原版 |
| CH-3回归 | 三项β、标准误、95%区间、月度Alpha、p值、调整后R² |
| 贡献分解 | 单月和月均的市场、规模、价值贡献与剩余收益 |
| 策略对照 | 在完全相同的有效月份和同一基准下比较 |
| 滚动暴露 | 12/36/60月窗口；历史不足时明确提示 |
| 风险情景 | 用固定历史β估算假设因子涨跌的贡献 |
| 本机证据诊断 | 无需密钥的规则诊断、情景提醒和实验卡草案 |
| AI研究助手 | 结合目标、规则改动和计算证据进行模型评审 |
| 原生文件导入与导出 | 月频/日频收益或净值；自有因子；HTML报告与CSV/JSON；不自动打开浏览器 |

软件解释已经得到的收益；不自动修改选股代码、运行策略回测、优化权重或执行交易。因子暴露较高不会自动被判为策略较差。

## 第一次使用

1. 直接使用72个月合成演示，点击“运行归因”。默认展示合成改动版减合成原版。
2. 查看“收益归因”和“策略对照”，区分收益、暴露和Alpha。
3. 选择“合成策略B · 高小盘暴露”并使用自身归因，可观察小盘暴露提醒。
4. 打开“AI研究助手”，选择研究目标，先点击“生成本机证据诊断”。这一步没有大模型调用。
5. 真实研究时，先“导入因子CSV”，再“导入我的策略”。使用相同日期与正确单位。

## 导入数据

因子CSV的标准列如下；导入窗口可映射其他列名。至少5个连续月份，建议36个月以上。MKT已经是市场超额收益；SMB、VMG应遵循你选择的模型定义；`rf`为月度无风险利率。

```csv
date,MKT,SMB,VMG,rf
2024-01,-0.02,0.01,0.005,0.0015
2024-02,0.03,-0.01,0.008,0.0015
```

以上仅为格式片段，不是可直接回归的完整数据。小数单位下 `0.01=1%`，也支持百分数单位及带 `%` 的数值。日期支持YYYY-MM、YYYYMM及可解析日期。软件检查重复、缺月、非数值和样本秩，但不认证用户文件是否为官方CH-3。

策略收益CSV示例：

```csv
date,strategy,return,benchmark_return
2024-01,我的原版,-0.01,-0.02
2024-02,我的原版,0.025,0.03
```

支持UTF-8/GB18030，单文件不超过10MB。选择日频收益时按已提供日期月内复利；月频净值需要前置月末基期。上传者需要确认首末月完整性、交易日是否遗漏以及费用口径。软件不重复扣费。

原论文因子方法可参考Liu, Stambaugh and Yuan (2019), *Size and Value in China*, [DOI](https://doi.org/10.1016/j.jfineco.2019.03.008)，数据获取请自行查看[作者数据库](https://www.mingshiim.com/database)并遵守其使用条件。本软件与论文作者及数据机构无隶属关系，不随包再分发其因子文件。

## AI设置

“模型设置”默认DeepSeek官方基础地址 `https://api.deepseek.com`，模型 `deepseek-flash`。在本机页面填写自己的API密钥，保存后勾选发送分析摘要，再点击“请AI评审”。保存连接不表示密钥、余额或网络已经通过验证。也支持Chat Completions兼容接口及本机回环模型服务。

密钥只在本机进程内存中保存，不写入项目、日志或导出报告；退出软件后清空。可选启动环境变量 `DEEPSEEK_API_KEY`。AI会收到当前统计摘要、策略名称、研究目标、规则说明和问题，不会自动收到原始CSV、完整逐月收益序列或逐股行情。摘要也可能包含策略信息，窗口明确显示目的地并要求勾选发送。接口可能计费。

本机回归是数值依据，大模型只解释摘要。证据引用和JSON结构会校验，数值由证据卡展示；语义正确性仍需复核。模型失败时保留本机诊断，切换分析条件后旧评审失效。默认暴露提醒线是可调产品设置，不是公认风险上限或自动降仓条件。

接口参考：[DeepSeek Chat API](https://api-docs.deepseek.com/) · [JSON输出](https://api-docs.deepseek.com/guides/json_mode/)。

## 方法与边界

\[
Y_t=\alpha+\beta_M MKT_t+\beta_S SMB_t+\beta_V VMG_t+\varepsilon_t.
\]

带截距OLS；Newey–West Bartlett HAC，默认3阶，不做小样本修正，区间和p值用正态参考。策略自身回归减rf；主动及改动差值回归不再减rf。所有对照使用当前回归的共同有效月份。

逐月分析收益等于三项贡献加Alpha与残差；月均剩余等于Alpha。该加法不能直接解释跨月复利累计收益。R²不是策略盈利排名，正Alpha不等于稳定能力，相关归因不是因果证明。默认p值未做多重比较校正；多次尝试、事后选择和短样本需要单独审视。

月收益计算的回撤是月末回撤，不等同逐日最大回撤。固定β的情景贡献不包含其他因子、Alpha和残差，不是未来总收益预测。平台不能仅凭收益推断持仓、行业、交易容量或真实成交约束。

## 数据与文件位置

内置合成数据在 `data/`，由 `scripts/generate_demo.py`、固定随机种子生成，72个月覆盖2020-11至2026-10。`data/manifest.json`记录哈希和来源性质。

可写文件保存在软件旁边的 `workspace/`：用户因子CSV、当前因子选择。恢复演示只切换来源，不删除已导入因子。策略CSV在内存处理，退出软件后清空。导出的报告包含输入收益，请自行保管。可使用 `--workspace <目录>` 或 `CH3_WORKSPACE` 指定可写目录。原生桌面程序不启动网页服务。

## 从源代码运行

Python 3.11以上，推荐3.13：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe desktop.py
```

无窗口启动的自动检查（用于测试与打包验证，不是网页服务）：

```bash
python desktop.py --self-test --self-test-output smoke.json --workspace workspace/smoke
```

该检查以离屏方式构造真实原生控件、计算归因、导出报告并保存五个页面图像，断言未启动浏览器或HTTP监听。Windows发行包已包含原生Qt组件。Linux持续集成使用离屏模式测试，尚未发布Linux桌面安装包。

源码保留 `server.py` 与 `static/` 供旧版网页开发兼容使用；桌面入口不调用它们，1.1.0的Windows包也不附带网页界面资产。

## 测试和打包

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe desktop.py --self-test --self-test-output smoke.json --workspace workspace/smoke
.\.venv\Scripts\python.exe -m pip install -r requirements-build-lock.txt
.\.venv\Scripts\python.exe scripts/build_windows.py
```

Windows构建采用PyInstaller onedir和动态Qt DLL。`release/`输出免安装ZIP及SHA-256。锁文件记录本次Windows/Python3.13构建环境；跨平台开发可用 `requirements.txt`。GitHub Actions运行Windows/Linux测试，另提供手动Windows构建工作流。

测试包含独立最小二乘与Bartlett HAC复算、收益恒等式、因子导入和恢复、CSV与净值转换，以及原生控件、异步结果失效、AI评审/失败降级和报告导出。AI测试使用模拟输出，不代表已验证某个真实账户的API余额或模型判断质量。

## English summary

Native CH-3 strategy attribution with OLS/HAC, common-month comparisons, rolling exposures, factor scenarios, native CSV dialogs and an optional evidence-first AI reviewer. Version 1.1 uses Qt Widgets/QPainter directly: **no browser, web engine or local HTTP service is needed**. All bundled examples are synthetic. Supply your own authorized data for real research. No trading or automatic strategy optimization is implemented.

Code: MIT. Bundled dependencies retain their own licenses; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
