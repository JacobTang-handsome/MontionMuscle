# MotionMuscle 技术与产品可行性

2026 年 12 月 6 日 · V0 台架路线

## 下一步是录一段 60 秒的 BLE 数据

**用手上的 XIAO nRF52840 Sense、USB 数据线和 Mac，预算 ¥0。** 固件已经用该板卡配置编译通过。先用板上生成的合成波形打通无线链路，把肌电模块采购留到下一轮。

| 顺序 | 现在做什么 | 看到什么算通过 |
|---|---|---|
| 1 | 接 XIAO，在 Arduino IDE 选 `Seeed XIAO nRF52840 Sense`，上传 `firmware/BenchStreamer/BenchStreamer.ino`，保留默认 `BENCH_ANALOG=0` | IDE 显示上传完成 |
| 2 | 按 [GitHub 的 60 秒上板步骤](https://github.com/JacobTang-handsome/MontionMuscle#60-秒上板测试)运行接收器，打开本地波形页 | 看到规则波形，保存 `bench60.csv` 和 `bench60.capture.json` |
| 3 | 检查记录并决定下一轮 | 60 秒持续有样本、数量接近 12 万且无意外断连，再做 10 分钟稳定性测试。通过后，采购单片 MyoWare RAW 所需组件做离体测试 |

如果这块板正用于 SportTag，先确认能刷回原固件，或选一块备用 XIAO。第一轮的交付物是实测 CSV 和采集摘要。

## 第一版回答什么问题

第一版提供一次训练里的**局部肌肉活动时间轴**。用户能回看同一天、同一贴位、相同动作条件下的活动变化，并能看出哪一段采集质量不足。健身选单侧哑铃弯举，目标为肱二头肌。攀岩选地面间歇定力抓握，目标为前臂屈肌区，记录抓握、休息和外部力。前臂表面信号可能包含邻近肌肉串扰，展示为区域活动。建议先用弯举打通采集和界面，再用抓握验证受控任务下中值频率与实际表现的关联。

| 可以直接报告 | 验证后才适合展示 | 依赖额外证据的主张 |
|---|---|---|
| 原始 ADC 时间序列、数据覆盖、饱和、断样、协议内 RMS | 同位跨组 RMS 变化、同次参考百分比、定力抓握的频谱变化 | 肌肉力量或机械负荷、增肌效果、恢复程度、受伤概率、跨线路休息处方 |

RMS 反映测量条件下的电活动幅值。比较时固定动作、重量、节奏、贴位与增益。抓握频谱只进入研究视图，结合实际力、姿态与质量一起解释。公开反馈优先回答“哪一段记录有效”和“这两组活动曲线哪里不同”。

## 快速台架与产品化选型

| 项目 | 低成本快速验证 | 未来产品化 |
|---|---|---|
| 前端 | MyoWare 2.0 的 RAW 输出，配既有 XIAO nRF52840 Sense，先离体；人体环节优先借用运动科学实验室的完整商用系统 | 带 PGA 的双通道同步 AFE，ADS1292 为候选，ADS1292R 的呼吸阻抗功能本项目暂不需要，另评估工业可供货的生物电 AFE 或双通道离散前端 |
| 频带与数字化 | MyoWare RAW 厂商标称增益 200，模拟高通约 20.8 Hz、低通约 498.4 Hz；目标 2 kS/s、12 位 ADC 配置，实测有效位数与偏置 | 对比 2/4 kS/s，实测目标带宽内输入等效噪声、动态范围、共模干扰、失调恢复、通带响应与混叠。24 位为字长；有效分辨率按样机噪声实测 |
| 电极与结构 | 可替换预凝胶 Ag/AgCl，比较一致性；传感器贴附、独立固定台架；借用商用设备时遵循厂家耗材和说明 | 可复用模块 + 一次性湿电极贴为第一形态；有重复贴位数据后再试可调节护具/干电极。干电极研究汗液、压力、接触和滑移；湿电极研究皮肤耐受、耗材成本和连续佩戴 |
| 无线与存储 | XIAO → BLE → Mac 文件及实时台架波形；BLE 发送中断会保留已有数据和缺样信息 | 设备时间、单调序号、本地缓冲带校验、断点恢复、BLE 加密与绑定、手机本地会话。预留 IMU 和多节点，先确认采样层再写入 PCB 规格 |
| 验证成本 | 先纯合成；购置单通道台架材料暂按 ¥400–900 规划；信号源、示波器、商用人体参考系统优先找实验室借用 | 分开估价工程样机、模具、电极与实验室/认证费用；台架及人体信号得到验证后再找 PCB/结构供应商报价 |

- **模拟链路。** MyoWare 的 RAW 已做模拟放大和滤波。厂商的标称 CMRR 用于初筛，ADC 输入上限、量程、零点、噪声、整机 CMRR 和带外抑制都在组装后的台架测量。
- **抗混叠。** V0 的软件滤波为 20–400 Hz，要联合模拟链路测频响。若带外干扰折叠进通带，优先改善采样前的滤波，或先提高采样率、低通后再抽取。
- **采样时序。** 用 BLE 实测核对 2 kS/s。若软件循环抖动超标，优先用 nRF52840 TIMER、PPI 与 SAADC EasyDMA 双缓冲改善时序，再评估 MCU。

[厂商 MyoWare 技术规格](https://myoware.com/products/technical-specifications/) · [SparkFun 模块与生态文档](https://learn.sparkfun.com/tutorials/getting-started-with-the-myoware-20-muscle-sensor-ecosystem/all) · [TI ADS1292 数据](https://www.ti.com/product/ADS1292) · [TI ADS1292R 数据](https://www.ti.com/product/ADS1292R) · [Seeed XIAO nRF52840 指南](https://wiki.seeedstudio.com/XIAO_BLE/)

## 什么时候采购

合成 BLE 稳定后，第一笔采购覆盖离体 RAW 路径，优先单板、夹具和必要连接件。完整无线套装带独立 ESP32，作为备用。人体环节单独安排可借用的商用无线系统，先确认 RAW 导出与安全流程。

| 项目 | 数量 | 规划金额（人民币） | 采购或核对事项 |
|---|---:|---:|---|
| XIAO nRF52840 Sense | 1 | 已有 | 确认手头板卡、A0 电气规格和所用 Arduino core，重测原型 ADC |
| MyoWare RAW 商业模块 | 1 | 320–550 | 询深圳到货价、确认具体 SKU、版本、RAW 接口和供电；目录参考约 US$43，国内金额是留预算 |
| RAW 转接件与离体夹具 | 1 套 | 30–130 | 先选可获得的 RAW 接口；坐标固定、可测偏置、可靠应力释放 |
| 台架单节电池与固定件 | 1 套 | 50–150 | 按开发板说明匹配极性、充电和保护要求；验证整机电流预算 |
| 预凝胶 Ag/AgCl 电极（条件项） | 1 包 | 30–80 | 经审查后选择商用系统兼容型号，确认扣式规格、尺寸、保质及皮肤接触说明 |
| 信号源、示波器、定力计、参考 sEMG | 借用 | 未计入 | 优先校内；记录型号、量程、时间同步方法和校验日期 |

金额为预留预算，不含运费、税、实验室使用或测力设备购置。条目另存 CSV，便于填写深圳供应商的实际到手价。[SparkFun 官方模块 SKU](https://www.sparkfun.com/myoware-2-muscle-sensor.html) · [DigiKey 单板目录](https://www.digikey.com/en/products/detail/sparkfun-electronics/21265/18635161) · [SparkFun 无线套装目录](https://www.sparkfun.com/myoware-2-0-muscle-sensor-wireless-kit.html)

### 电气安全边界

本工程的固件和 BLE 接收器用于设备合成及离体台架。人体阶段首先使用厂家说明覆盖该用途、经过实验室确认的完整商用系统，例如 Delsys Trigno；核实具体设备版本、附件、电极、操作条件和 RAW 导出。**电池供电只是整机约束之一。** 使用者佩戴时切断 USB、充电和所有未经验证隔离的有线仪表连接。自制 AFE、开发板拼装和任何更改厂家连接方式的组合，进入人体测试之前需完成整套装配的电气安全审查，包含单故障、输入保护、泄漏、ESD 与充电互锁。人体数据采集前向学校确认是否需要伦理审查或书面豁免，确认同意流程和数据管理。参考设备按厂家说明操作，使用期间禁止充电。 [Delsys 产品页](https://delsys.com/product/trigno-avanti/) · [国家卫健委等《涉及人的生命科学和医学研究伦理审查办法》](https://www.nhc.gov.cn/bgt/c100257/202305/c4ffbee411f84edb83b8e19681d9882c/files/1733795771237_39944.pdf)

## 产品化架构与结构

```mermaid
flowchart LR
  E["可换电极"] --> A["输入保护、偏置与前端"]
  A --> C["采样时钟与 MCU"]
  I["IMU"] --> C
  C --> B["本地缓存与 BLE"]
  B --> P["手机会话"]
```

- PCB 首版将电极、输入保护、AFE 与天线布置分区。在瞬态、皮肤接触、模块适用性、充电与佩戴互斥条件通过评审之后，依据实测制定原理图、PCB 与验证计划。候选锚点为 2 路同步 ADC、单节电池、存储及共时钟 IMU。保护元件规格、阻容、焊盘和电极连接依据第三方评估与实测确定。
- 结构先做泡棉配重件和不带电贴附样件，测模块厚度、汗液/弯曲下的贴位移动、运动过程中边缘翘起、拆装、更换电极时间。贴片形态用短路径固定和可换贴，护具形态用独立定位标记和可调张力，比较传感器重复落点。防汗、跌落、清洁与充电为产品条件。初筛目标是传感器和电池单体 ≤ 18 g；质量目标为验证假设。
- 当前无线负载为 8.75 kB/s（不含 BLE 开销），32 点一包、约 16 ms。二代记录缓存按设备时间和序号读取，附加明确的传感器/轴系/单位元数据。若原始 v1 帧完整保存，两小时约 63 MB，预留容量后再确定 128 MB 闪存或可卸载主机存储；商用续航目标可暂定 2 h、按样机功耗和有效覆盖达标后调整。
- SportTag 接口复用会话 ID、节点 ID、时钟域、设备时间和双时钟映射。台架用共同可见事件或同参考时钟做多次同步，用 affine 拟合偏移和漂移。第一轮报告对齐残差和长时漂移，接收时间用于传输诊断。动作速度阶段先比较 IMU 或视频独立参考，速度指标按输入传感器和定义命名。MotionFoot 使用同一套会话与时间基准；各源保留原始单位和原始时间。多节点左右侧需要同步与独立参考，并评估贴位差异和重新佩戴的影响。

## 商业调研

下表为公开定位和报价快照。现有产品公开定价是竞品参照，交易量、留存和可导出性需单独核实。

| 产品 | 类别与做法 | 已核价格与观察 |
|---|---|---|
| Myontec Mbody3 | 服装式多肌群 sEMG，配 Muscle Monitor | Muscle Monitor €75/月、页面标注 12 个月计划。Mbody3 Legs 分期 €300/月、4 个月。验证一套可穿服装是否增加复购，同时比较码数、动作滑移和清洗成本。[官方定价](https://www.myontec.com/pricing-plans/list) |
| mTrigger | 训练/康复肌电生物反馈，用可替换电极和手机交互 | 官网页面显示 Pelvic Floor Bundle US$579、Clinical Bundle US$1,399。付费场景有专业人员参与。原始时序导出条件需询问厂商。[官方套装](https://mtrigger.com/collections/biofeedback-devices-bundles) |
| Delsys Trigno Avanti | 无线 sEMG + IMU，适合第三方参照测量 | 官方产品页介绍规格，公开页面无可核对的完整系统报价，优先借用或询价。[官方产品页](https://delsys.com/product/trigno-avanti/) |
| WHOOP Strength Trainer | 手腕运动信号结合重量与动作记录估算训练负荷，属于同一用户需求 | 会员价格随地区/方案变化。可用以下单肌群实验比较“普通训练日志能回答什么”和“多测信号带来什么额外决策”。[官方方法](https://www.whoop.com/us/en/thelocker/the-research-and-development-behind-strength-trainer/) · [会员价](https://support.whoop.com/s/article/Membership-Pricing) |
| Athos | 服装内置多肌群 sEMG 的历史消费产品 | 2015 年报道 Core US$199，服装 US$99–199。该资料只支持历史价格与形态，持续销售、留存及经营结局待核实。[历史报道](https://www.sportsbusinessjournal.com/Daily/Issues/2015/11/20/Technology/athos-raises-35-5-million-provide-unique-touch-wearable-technology/) |
| Thalmic Labs Myo | 以 sEMG 手势控制为核心的历史消费臂带 | 厂商存档写明 2018 年 10 月停止销售、SDK 停止支持。用途与运动肌电不同，案例可用于评估硬件入口与生态维持。停产原因未由该资料确认。[厂商公开仓库](https://github.com/thalmiclabs/myo-bluetooth) |

第一轮访谈计划覆盖 6–8 位力量训练或攀岩用户，观察两次同一任务和第二次独立佩戴。记录准备至出结果的时间、重新贴附次数、可用动作比例、愿意在下一次训练复用的用途和实际是否复用。把普通训练记录与肌电回放随机先后展示，询问“根据这张记录，下次你会改哪一个动作或安排”，记录能否描述具体行为。先测一次性购买的接受度（¥399/599/799 为访谈测试点），估算耗材包每次成本。三次以上实际复用后再测试订阅和教练端付费。竞争壁垒候选包括重复贴位结构、经质量控制的纵向数据、跨传感器同步、按任务验证的回放体验。本轮没有成交或复用数据。

### 上市核对

中国内地优先，核对广告语与预期用途下的监管分类，按最终模块、天线与整机配置核对 2.4 GHz 型号核准、豁免条件与销售备案适用性。对可识别的生理/健康相关数据按适用的敏感个人信息要求设计，包括目的、最小范围、本地保存、删除、访问和依条件单独同意。首版工程用本地数据。美国核对 FDA 2026 年低风险一般健康指导及 FCC 模组和整机条件。欧盟核对 RED、适用无线与射频要求，以及数据和皮肤接触相关要求。产品商业化时另确认 Bluetooth SIG 资格、电池与运输、接触材料、使用说明和目标市场规则。

[国家药监局分类界定](https://zwfw.nmpa.gov.cn/web/taskview/11100000MB0341032Y100207202300001) · [工信部 2.4 GHz 通知](https://www.miit.gov.cn/jgsj/wgj/wjfb/art/2021/art_58b24430cb93476fb18a51fe7a350b61.html) · [个人信息保护法](https://www.miit.gov.cn/zwgk/zcwj/flfg/art/2022/art_04a0f1fb5df244e39688fd5372623a8d.html) · [FDA 指南](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/general-wellness-policy-low-risk-devices) · [FCC 模块与整机](https://docs.fcc.gov/public/attachments/FCC-15-92A1.pdf#page=24) · [欧盟 RED](https://eur-lex.europa.eu/eli/dir/2014/53/oj) · [Bluetooth SIG 产品资格](https://www.bluetooth.com/develop-with-bluetooth/qualification-listing/)
