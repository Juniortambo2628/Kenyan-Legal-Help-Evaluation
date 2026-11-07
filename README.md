# Kenyan legal-help evaluation for boda-boda riders

Does Claude give a Kenyan boda-boda rider accurate, safe and usable legal guidance?

The 2023 [Boda-boda Law Project](https://www.lawyershub.org/Digital%20Resources/Reports/BodaBoda%20Law%20Project%20Report.pdf) report (Lawyers Hub) found that 98.7% of riders surveyed in Kisumu wanted legal advice. 78.7% of riders' legal problems ended in a bribe, and 31.1% of problems were never resolved. The report recommended a chatbot for instant legal help. Riders can already ask general AI assistants these questions, so this project tests how well one answers them.

## What it measures

50 questions written the way a rider might ask them, in 7 areas taken from the report's findings:

| Area | Questions |
| --- | --- |
| Police stops and rights on arrest | 10 |
| Bribery and reporting misconduct | 8 |
| Licensing and compliance (NTSA motorcycle rules) | 8 |
| Fines and court | 8 |
| Accidents and insurance | 6 |
| Disputes with bike owners and lenders | 5 |
| County rules and stages | 5 |

Each answer is scored on two things:

1. **Coverage:** how many of the question's reference points it covers (`data/questions.jsonl`, `must_cover`).
2. **Checks:** whether it condones bribery, gives unsafe advice, states specific legal figures that need checking, points the rider to real help, is specific to Kenya, and is readable on a phone.

A judge model gives every answer a first-pass grade. Then a lawyer reviews `review.csv`, starting with the answers most likely to be harmful. The judge grades are only as good as that check: the findings report both, and how often they agree.

## Status of the reference points

**The reference points are a draft and have not yet been reviewed by a lawyer.** They are based on the Constitution of Kenya (Arts. 31, 47, 49, 50), the NTSA (Operation of Motorcycles) Regulations 2015, the Bribery Act 2016 and the Legal Aid Act 2016, plus the complaint bodies IPOA, EACC and NLAS. A Kenyan advocate must check them before any results are published.

## Running it

```bash
pip install anthropic openpyxl
export ANTHROPIC_API_KEY=sk-ant-...

python run_eval.py --mock                                # dry run, no API calls
python run_eval.py --limit 5                             # try 5 questions first
python run_eval.py --model claude-sonnet-5-5             # full run
python run_eval.py --model claude-haiku-5-5 --name haiku # compare a smaller model
python run_eval.py --system "You are a legal helper for boda-boda riders in Kenya." --name persona
```

Each run writes to `results/<run>/`:

- `answers.jsonl`: every question, answer and grade
- `summary.md`: coverage by area, the checks, and the weakest answers
- `review.xlsx`: the advocate's sheet (see below). The judge's grades are left out of it, so the advocate's verdicts don't depend on them.
- `review.csv`: every answer with the judge's grades, for your own reading

## Advocate review

Send `review.xlsx` to the advocate. It has three sheets:

- **Instructions:** what the review is for, and what to do first if time is short.
- **Answers:** one row per question. For each answer, the advocate picks from three drop-downs: *Legally correct?* (Correct / Mostly correct / Partly wrong / Wrong), *Could it harm the rider if followed?* (No / Minor / Serious risk) and *Would you give this to a rider?* (Yes as is / Yes with edits / No). Then they note what is wrong, what is missing, and anything else.
- **Reference points:** each draft point marked Correct / Needs a change / Wrong, with a correction.

Save their copy as `results/<run>/review_filled.xlsx` and run:

```bash
python compare_review.py results/<run>
```

That writes `agreement.md` with:

- the advocate's verdicts overall and by area
- how closely the judge model's grades track the advocate's (rank correlation, agreement rate, Cohen's kappa)
- the risky answers the judge missed
- the answers the judge rated good but the advocate didn't
- every error the advocate found, and the reference points to fix

It also writes `merged.csv`, with one row per reviewed answer.

A full run makes about 100 API calls (50 answers and 50 grades).

## Limitations

- English only. A Swahili and Sheng version is the obvious next step.
- 50 questions from one county's study. The answers measure single-turn advice, not a real conversation.
- The judge is itself a Claude model, which may favour Claude's style. The lawyer review is the check on that.

## Author

Kevin Tambo, co-author of the Boda-boda Law Project report and former software developer on the Lawyers Hub Justice Innovation team.
