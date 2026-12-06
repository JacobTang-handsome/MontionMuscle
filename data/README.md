# 数据集

示例由软件按固定种子 42 生成，2,000 Hz、单通道、12 位 ADC 码。每组输出 `raw.csv`、`events.csv` 和来源说明 `raw.capture.json`。Git 仓库保留生成器和 `examples/` 下的参考指标。

- `curl_faults` 为 36 s，2 组各 5 次，含缺样、ADC 削顶与低频扰动。
- `grip_clean` 为 59 s，6 个抓握段，合成载波为 119、113、107、101、95、89 Hz。

软件模拟由 `python3 -m motionmuscle simulate curl DIRECTORY --faults` 或 `python3 -m motionmuscle simulate grip DIRECTORY` 重建。
