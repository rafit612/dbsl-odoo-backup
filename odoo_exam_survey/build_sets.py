# Run inside `odoo-bin shell -d dbsl_odoo2`; SETS_DIR holds set2_final.json .. set5_final.json.
# Creates Sets 2-5 with the same settings as Set 1 (survey 23) and brands all five.
import json, os

BASE_ID = 23
BASE_TITLE = "Odoo Functional Consultant — DBSL Certification (100 Marks)"
Survey = env["survey.survey"]
Q = env["survey.question"]
base = Survey.browse(BASE_ID)
assert base.exists() and "100 Marks" in base.title, base.title


def intro(level_b, level_i):
    return f"""
<h3>Odoo Functional Consultant Certification</h3>
<p><b>A certification exam from Dot BD Solutions Limited and MySkillVora.</b>
Students who pass receive a certificate issued on behalf of <b>Dot BD Solutions Limited</b>
and the <b>MySkillVora</b> Odoo course.</p>
<p>This exam follows the format of the official Odoo Functional Certification.</p>
<ul>
  <li><b>Level: Beginner &amp; Intermediate</b> — {level_b} beginner and {level_i} intermediate questions across all 13 topics.</li>
  <li><b>100 questions, 100 marks</b> — one correct answer per question.</li>
  <li><b>Time limit: 75 minutes.</b> The exam is submitted automatically when time runs out.</li>
  <li><b>Correct answer: +1. Wrong answer: −0.5. Unanswered: 0.</b>
      If you are not sure, you may leave a question blank.</li>
  <li><b>Pass mark: 70%.</b></li>
  <li>You may go back to earlier questions before submitting.</li>
  <li>Topics: Sales, Point of Sale, CRM, Purchase, Inventory, Accounting, Project,
      Human Resources, Expenses, Approvals, Timesheets, Helpdesk, Manufacturing.</li>
</ul>
<p>Enter your name and email first so we can send you your result.</p>
"""


DONE = """
<h3>Thank you — your exam has been submitted.</h3>
<p>Your score is shown above.</p>
<ul>
  <li><b>70% or more:</b> congratulations, you passed! Your certificate, issued on behalf of
      <b>Dot BD Solutions Limited</b> and <b>MySkillVora</b>, will be sent to your email address.</li>
  <li><b>Below 70%:</b> you have one more attempt. Review the topics where you lost marks in the
      MySkillVora / Odoo University course before you try again.</li>
</ul>
<p>Remember: each wrong answer costs ½ mark, so on the real Odoo certification it pays to skip questions you are unsure of.</p>
<p>For questions about your result, contact <b>Dot BD Solutions Limited</b> — info@dotbdsolutions.com.</p>
"""

SETTINGS = ["survey_type", "questions_layout", "questions_selection", "users_can_go_back", "progression_mode",
            "access_mode", "users_login_required", "scoring_type", "scoring_success_min", "certification",
            "is_time_limited", "time_limit", "is_attempts_limited", "attempts_limit",
            "certification_report_layout", "certification_mail_template_id"]
vals_base = {}
for f in SETTINGS:
    if f in Survey._fields:
        v = base[f]
        vals_base[f] = v.id if hasattr(v, "_name") else v

# Set 1: title + branding (questions untouched)
base.write({
    "title": BASE_TITLE + " — Set 1",
    "description": intro(48, 52),
    "description_done": DONE,
})
print("SET1 id=%d title=%s" % (base.id, base.title))

for n in (2, 3, 4, 5):
    title = BASE_TITLE + " — Set %d" % n
    if Survey.with_context(active_test=False).search_count([("title", "=", title)]):
        print("SET%d exists — skipped" % n)
        continue
    data = json.load(open(os.path.join(os.environ["SETS_DIR"], "set%d_final.json" % n)))
    lb = sum(1 for s in data for q in s["questions"] if q["level"] == "Beginner")
    li = sum(1 for s in data for q in s["questions"] if q["level"] == "Intermediate")
    s = Survey.create(dict(vals_base, title=title, description=intro(lb, li), description_done=DONE))
    seq = 1
    Q.create({"survey_id": s.id, "title": "Candidate details", "is_page": True, "sequence": seq}); seq += 1
    Q.create({"survey_id": s.id, "title": "Full name", "question_type": "char_box",
              "constr_mandatory": True, "save_as_nickname": True, "sequence": seq}); seq += 1
    Q.create({"survey_id": s.id, "title": "Email address", "question_type": "char_box",
              "validation_email": True, "constr_mandatory": True, "save_as_email": True, "sequence": seq}); seq += 1
    k = 0
    for sec in data:
        Q.create({"survey_id": s.id, "title": sec["section"], "is_page": True, "sequence": seq}); seq += 1
        for q in sec["questions"]:
            k += 1
            Q.create({
                "survey_id": s.id, "title": q["q"], "question_type": "simple_choice",
                "constr_mandatory": False, "sequence": seq,
                "suggested_answer_ids": [(0, 0, {"value": o, "sequence": i + 1, "is_correct": i == q["correct"],
                                                 "answer_score": 1.0 if i == q["correct"] else -0.5})
                                         for i, o in enumerate(q["options"])],
            }); seq += 1
    s.invalidate_recordset()
    print("SET%d id=%d questions=%d max=%.0f pass=%.0f%% time=%.0fmin access=%s attempts=%s cert=%s"
          % (n, s.id, k, s.scoring_max_obtainable, s.scoring_success_min, s.time_limit,
             s.access_mode, s.attempts_limit, s.certification))
env.cr.commit()
