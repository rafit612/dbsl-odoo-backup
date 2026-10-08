# Run inside `odoo-bin shell -d dbsl_odoo2` with survey_final.json next to it.
# Creates the DBSL Odoo Functional mock certification as an Odoo 20 survey.
import json, os

TITLE = "Odoo Functional Consultant — Mock Certification (100 Marks)"
data = json.load(open(os.environ["SURVEY_JSON"]))
Survey = env["survey.survey"]

old = Survey.with_context(active_test=False).search([("title", "=", TITLE)])
if old:
    print("EXISTS", old.ids, "- not creating a duplicate")
else:
    desc = """
<h3>DBSL Odoo Functional Consultant — Mock Certification</h3>
<p>This exam follows the format of the official Odoo Functional Certification.</p>
<ul>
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
    survey = Survey.create({
        "title": TITLE,
        "survey_type": "assessment",
        "description": desc,
        "questions_layout": "page_per_question",
        "questions_selection": "all",
        "users_can_go_back": True,
        "progression_mode": "number",
        "access_mode": "public",
        "users_login_required": False,
        "scoring_type": "scoring_without_answers",
        "scoring_success_min": 70.0,
        "certification": True,
        "is_time_limited": True,
        "time_limit": 75.0,
        "is_attempts_limited": True,
        "attempts_limit": 1,
    })
    Q = env["survey.question"]
    seq = 1
    # candidate details (not scored)
    Q.create({"survey_id": survey.id, "title": "Candidate details", "is_page": True, "sequence": seq}); seq += 1
    Q.create({"survey_id": survey.id, "title": "Full name", "question_type": "char_box",
              "constr_mandatory": True, "save_as_nickname": True, "sequence": seq}); seq += 1
    Q.create({"survey_id": survey.id, "title": "Email address", "question_type": "char_box",
              "validation_email": True, "constr_mandatory": True, "save_as_email": True, "sequence": seq}); seq += 1
    n = 0
    for sec in data:
        Q.create({"survey_id": survey.id, "title": sec["section"], "is_page": True, "sequence": seq}); seq += 1
        for q in sec["questions"]:
            n += 1
            Q.create({
                "survey_id": survey.id,
                "title": q["q"],
                "question_type": "simple_choice",
                "constr_mandatory": False,
                "sequence": seq,
                "suggested_answer_ids": [(0, 0, {
                    "value": opt, "sequence": i + 1,
                    "is_correct": i == q["correct"],
                    "answer_score": 1.0 if i == q["correct"] else -0.5,
                }) for i, opt in enumerate(q["options"])],
            }); seq += 1
    env.cr.commit()
    survey.invalidate_recordset()
    print("CREATED id=%s questions=%d max_score=%s pass=%s%% time=%smin certification=%s published=%s"
          % (survey.id, n, survey.scoring_max_obtainable, survey.scoring_success_min,
             survey.time_limit, survey.certification, getattr(survey, "active", True)))
    print("URL", survey.get_base_url() + "/odoo/survey/%d" % survey.id)
