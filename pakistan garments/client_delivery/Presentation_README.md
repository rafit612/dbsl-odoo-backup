# What to use for the recording

Use **Garments_Demonstration_Presentation.pptx** as the short audience presentation. It has **10 slides**, covering the introduction, business problem, solution, workflow, scope and closing. Practical transaction slides and detailed appendices are excluded from this deck.

1. Show audience slides **1–6** for the introduction and transition to Odoo.
2. Record **Odoo** while privately following **Recording_Companion.html scenes 5–53** in sequence. All setup, manual-entry values and practical instructions remain there. Starting from blank means those prerequisite steps still need to be performed.
3. Return to audience slides **7–10** for the outcome, scope, pilot and questions.

Companion scene numbers are independent of the short PowerPoint slide numbers. The full companion remains available, including opening narration and detailed reference tables. Its practical content has not been removed. Refresh its browser tab to see the scene labels and updated presentation guidance.

## Files

- `Garments_Demonstration_Presentation.pptx`: the 10-slide audience deck to use now.
- `Garments_Demonstration_Presentation.pdf`: PDF of the same short deck.
- `Recording_Companion.html`: full private narration and practical actions, starting from a blank business database.
- `Garments_Presenter_Script.pdf` and `Demonstration_Presentation_Script.md`: full private recording script; their numbered entries refer to the detailed companion sequence, not the short audience deck.
- `Garments_Detailed_Reference.pptx` / `.pdf`: the earlier 92-slide version retained as a reference, not needed for the audience recording.

## Rebuild

`presentation_source/build_presentation.py` builds the detailed reference PPTX, companion and full scripts. `presentation_source/build_audience_deck.py` builds the short audience PPTX. Export the appropriate PPTX to PDF using PowerPoint or LibreOffice. Practical content lives in `presentation_source/content.py`; audience content lives in `build_audience_deck.py`.
