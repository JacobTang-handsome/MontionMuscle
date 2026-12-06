# MotionMuscle V0

面向运动训练的单通道无线 sEMG 原型。首批任务是单侧哑铃弯举和地面间歇定力抓握。

**下一步用现有 XIAO 录一段 60 秒的合成 BLE 数据。** 目标板已编译通过。打开 [60 秒上板测试](#60-秒上板测试)开始，现阶段已有板卡、USB 数据线和 Mac 即可。

- [当前进度和验收证据](docs/Progress.md)
- [技术可行性、选型和商业调研](docs/Feasibility.md)
- [台架验收、人体试验和阶段路线](docs/Validation.md)
- [单通道 BOM 和采购清单](docs/BOM.csv)

## 60 秒上板测试

1. **刷入合成固件。** 用 USB 数据线接 XIAO。在 Arduino IDE 的 **Seeed nRF52 Boards** 板卡包里选择 **Seeed XIAO nRF52840 Sense**（FQBN `Seeeduino:nrf52:xiaonRF52840Sense`），选对应串口。打开 `firmware/BenchStreamer/BenchStreamer.ino`，保留默认 `BENCH_ANALOG=0`，点上传。固件已在 Seeed core 1.1.13 上编译通过。若这块板正跑 SportTag，先确认能刷回原固件或换备用板。 [Seeed 板卡说明](https://wiki.seeedstudio.com/XIAO_BLE/)
2. **录制。** 在仓库根目录打开终端，运行以下命令。采集期间访问 `http://127.0.0.1:8765`，看最近约 0.5 秒的波形。若系统提示，允许终端使用蓝牙。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install bleak
mkdir -p run_capture
python -m motionmuscle capture run_capture/bench60.csv --seconds 60 --live 8765
python -m motionmuscle analyze run_capture/bench60.csv run_bench60 --html
```

**第一次通过的标志**是能看到持续的规则波形，`run_capture/bench60.capture.json` 显示 `source` 为 `device_synthetic`、`stop_reason` 为 `duration_elapsed`，且 `samples` 接近 120,000。`run_bench60/session.html` 可离线回看。

| 遇到的情况 | 先检查 |
|---|---|
| Arduino IDE 没有板卡串口 | 确认 USB 线可传数据，重新插拔后检查 IDE 的端口列表 |
| 扫描不到设备 | 查看 IDE 是否报告上传完成，确认 Mac 蓝牙和终端的蓝牙权限，靠近板子重试 |
| 能连上但没有有效包 | 确认上传的是 `BenchStreamer`，断开其他 BLE 客户端，再检查 ATT MTU 是否满足 ≥ 143 |
| 中途断连 | 保留这次 CSV 和摘要，下一轮换一个文件名 |

60 秒跑通后，用新文件名把 `--seconds` 改为 `600` 做稳定性测试，再进 MyoWare RAW 离体台架。只有离体 ADC 测试才启用 `BENCH_ANALOG=1`，接信号源前核对 ADC 量程与厂商文档。人体采集使用经确认的完整商用系统。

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

## 线协议 v1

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
