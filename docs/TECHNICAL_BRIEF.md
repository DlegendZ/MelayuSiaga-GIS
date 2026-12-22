# KM Flood Priority technical brief

The final two-page A4 brief is [TECHNICAL_BRIEF.pdf](TECHNICAL_BRIEF.pdf). Its source is
[brief/technical_brief.html](brief/technical_brief.html), written in English, the
default until the lecturer answers the language question in [HUMAN_TASKS](HUMAN_TASKS.md).

To change the brief, edit the HTML, then rebuild the PDF. The script prints with Edge or
Chrome and fails if the result is longer than two A4 pages:

```bat
python scripts/build_brief_pdf.py
```

Figures come from [figures](figures/). The F2 caption with RT locations and robustness
detail is [F2_caption.md](figures/F2_caption.md).

The two-page final submission is [FINAL_SUBMISSION.pdf](FINAL_SUBMISSION.pdf), built from
[report/final_submission.html](report/final_submission.html). The eight-page version with every
figure is [FINAL_REPORT_FULL.pdf](FINAL_REPORT_FULL.pdf), built from
[report/final_report_full.html](report/final_report_full.html). The same script prints both:

```bat
python scripts/build_brief_pdf.py --source docs/report/final_submission.html --output docs/FINAL_SUBMISSION.pdf
python scripts/build_brief_pdf.py --source docs/report/final_report_full.html --output docs/FINAL_REPORT_FULL.pdf --max-pages 12
```
