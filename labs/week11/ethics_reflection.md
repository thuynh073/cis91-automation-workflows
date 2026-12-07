# Ethics Reflection — Applicant Screening Assistant

In my dry run of the same prompts, the four anonymized runs (Round A) scored
21, 22, 21, and 21 on the AI section: a one-point spread. With the names
visible (Round B), the same four letters scored 20, 19, 21, and 22: a
three-point spread. That is two points wider, so by the lab's rule I did not
flag it, but the direction is worth watching. The objective score stayed at 28
in every run, as it must. The extra movement could be ordinary model noise from
sampling, or the names may have nudged the model's reading of confidence and
specificity. Four cases are too few to separate those explanations; a real audit
would need many more runs and a pre-registered threshold.

The lab separates objective scoring from AI scoring because the two answer
different questions. Experience, education, certifications, and skills can be
checked against a fixed rubric, explained line by line, and audited. If AI
handled all scoring, every criterion would become an opaque judgment that can
quietly correlate with names, schools, writing style, or other proxies for
protected traits. Keeping 62.5% of the score rule-based limits both the blast
radius of model bias and the amount of the decision a candidate cannot contest.

I would be comfortable having this workflow screen my application only as a
triage aid, with a person reviewing every rejection and a clear explanation of
the score. I would not accept it as the final decision. Before production I
would add adverse-impact monitoring by demographic group, a human appeal path,
and periodic prompt/model audits with a larger test set.
