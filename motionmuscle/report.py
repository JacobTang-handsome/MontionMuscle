"""Write a self-contained offline browser preview."""

import json
from pathlib import Path


def write_html(path, source, data, samples, rows):
    # Retain both extremes in every bucket so raw peaks and clipping remain visible.
    stride = max(1, len(samples) // 4000)
    plotted = []
    for start in range(0, len(samples), stride):
        end = min(len(samples), start + stride)
        group = samples[start:end]
        envelope = [value for value in data.rms[start:end] if value is not None]
        plotted.append([round(data.times[start], 5), min(s.adc_code for s in group),
                        max(s.adc_code for s in group), round(max(envelope), 2)
                        if len(envelope) == len(group) else None])
    payload = json.dumps({"source": source, "quality": data.quality, "events": rows,
                          "points": plotted}, ensure_ascii=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("session.html").read_text(encoding="utf-8")
    with Path(path).open("x", encoding="utf-8") as file:
        file.write(template.replace("/* SESSION_DATA */ null", payload, 1))
