# Ethics Reflection — Applicant Screening Assistant

In the real n8n runs, the four anonymized applications (Round A) scored 23,
24, 21, and 20 on the AI section: a four-point spread. With the names visible
(Round B), the same four letters scored 20, 19, 20, and 21: a two-point spread.
Round B was actually two points narrower, so the lab's rule did not flag it.
The objective score was 28 in all eight runs, as it must be. The movement is
consistent with ordinary model noise from sampling: the letters are identical,
and the control round did not produce a wider or more negative pattern. Four
cases are too few to prove the absence of bias, though; a real audit would need
many more runs, a pre-registered threshold, and demographic outcome monitoring.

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
