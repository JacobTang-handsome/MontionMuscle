# MotionMuscle V0

面向运动训练的单通道无线 sEMG 原型。首批任务是单侧哑铃弯举和地面间歇定力抓握。当前 V0 是离体台架版本。

- [当前进度和验收证据](docs/Progress.md)
- [技术可行性、选型和商业调研](docs/Feasibility.md)
- [台架验收、人体试验和阶段路线](docs/Validation.md)
- [单通道 BOM 和采购清单](docs/BOM.csv)

## 运行两套示例

需要 Python 3.10+。分析与合成无需额外依赖。在项目根目录运行，输出用新的目录名。

```sh
python3 -m motionmuscle simulate curl run_data/curl_faults --faults
python3 -m motionmuscle simulate grip run_data/grip_clean

python3 -m motionmuscle analyze run_data/curl_faults/raw.csv run_curl \
  --events run_data/curl_faults/events.csv --notch 50 --html

python3 -m motionmuscle analyze run_data/grip_clean/raw.csv run_grip \
  --events run_data/grip_clean/events.csv --spectrum --html
```

用浏览器打开各输出的 `session.html`。原始样本文件、归一化分段指标、质量与窗口文件均以开放格式保存。原始层为 ADC 码。事件使用首个记录样本为 0 s，首版支持手工标注 `rest`、`reference`、`rep`、`set`、`hold`。百分比是同次参考动作 RMS 的百分比，要求有效静息与参考标注；代码不假定这是 %MVC。RMS 用后向 50 ms 窗，20–400 Hz 双二阶节带通，默认保留工频，以显式参数启用陷波器。图以时间桶峰值显示，汇总以原始分辨率计算。探索用频谱只对抓握段开启，按 Welch 合成谱、去掉起止各 250 ms。无效窗口不进行插补。

## 离体无线台架

1. Arduino IDE 安装 **Seeed nRF52 Boards**（支持 Bluefruit 的非 mbed core）并使用 `Seeed XIAO nRF52840 Sense`。 [Seeed 板卡安装及 Bluefruit](https://wiki.seeedstudio.com/XIAO_BLE/)
2. 打开 `firmware/BenchStreamer/BenchStreamer.ino`，以默认合成模式编译上传。已用本机 C++ 验证固件帧编码；目标板编译与无线实测需实际板卡和相应 SDK。在连接、打开通知与 MTU 达标后开始发帧。
3. 安装可选的 BLE 接收依赖，开启蓝牙权限后录制。例如下列命令创建 CSV、接收信息和本机实时波形。存在多个节点时用 `--address` 选择；当前固件每次会话单节点，记录中断后新开文件。
4. 完成合成 BLE 验收后，才为离体台架把 `BENCH_ANALOG` 设为 1，确认信号源、电位、ADC 量程和连接符合板卡及模块说明。**台架组合和源码未放行人体佩戴。**

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install bleak
mkdir -p run_capture
python -m motionmuscle capture run_capture/bench.csv --seconds 60 --live 8765
python -m motionmuscle analyze run_capture/bench.csv run_bench --html
```

在采集期间打开 `http://127.0.0.1:8765` 查看最近约 0.5 s 波形。记录端会保留异常和中断之前的数据。ADC 精度、无线吞吐与采样稳定性需通过台架验收。

### 线协议 v1

两个私有 128 bit UUID 见 `motionmuscle/protocol.py`。小端，12 B 头，后接 1–32 个 4 B 样本。固件固定 32 点一发，需要 ATT MTU ≥ 143，采样频率名义 2 kS/s。当前 BLE 为开放的离体开发传输。

| 内容 | 类型 |
|---|---|
| 版本、数据来源、样本数、节点 | 各 uint8；数据来源 0 设备合成 / 1 离体 ADC / 2 软件合成 |
| 第一采样序号、第一设备微秒时戳 | 各 uint32；设备端可回绕，接收端解回绕 |
| 单个记录 | 相对本帧首样本的微秒偏移 uint16，12 位 ADC 码以 uint16 打包 |

设备以采样序号暴露无法及时采集或通知的区间；主机接收时间不用于肌电时序。文件中的缺样统计只覆盖首末已收样本之间。可能因无线卡顿丢弃不完整块，完整会话的结束未确认时使用 `.capture.json` 的终止状态标记。当前架构支持足够短的台架验证；跨节点时钟映射、加密及重传计划见技术报告。

## 测试

```sh
python3 -m unittest discover -s tests -v
mm_fixture_dir=$(mktemp -d)
c++ -std=c++11 -Wall -Wextra -Werror tests/frame_fixture.cpp -o "$mm_fixture_dir/frame_fixture"
MM_FRAME_FIXTURE="$mm_fixture_dir/frame_fixture" python3 -m unittest discover -s tests -v
```

首阶段交付包括报告、BOM、离体固件、BLE 接收器、实时预览、离线分析、合成测试集和验证计划。商用人体采集、PCB 投产、实际贴片/护具和原生手机 App 需要阶段验收数据。
