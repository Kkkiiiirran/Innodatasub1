from pathlib import Path
p = Path(__file__).with_name("build_video_t2.py")
s = p.read_text(encoding="utf-8")
R = [
 ('"Is the valve open or closed?"', '"Open or closed?"'),
 ('"Do two pipes join at a dot, or only cross?"', '"Joined, or just crossing?"'),
 ('"And which way does the check valve let fluid flow?"', '"Which way does the check valve flow?"'),
 ('We asked a current AI model {total} questions', 'We asked an AI model {total} questions'),
 ('"Hi judges, I am Kiranpreet Kaur, team Line of Sight. This is PipingFlow, our entry for Track 2, the Visual Task Factory."',
  '"Hi judges, I am Kiranpreet Kaur, team Line of Sight. This is PipingFlow, our Track 2 entry."'),
 ('"Engineers use these diagrams to decide what is safe to open, close or service. A hollow valve is open. A filled one is closed."',
  '"Engineers use these diagrams to decide what is safe to open or service. A hollow valve is open, a filled one is closed."'),
 ('"Pipes join only where there is a solid dot. Without one, they simply cross, and nothing mixes."', '"Pipes join only at a solid dot. Without one, they just cross."'),
 ('"A check valve lets fluid pass one way only. Miss any of these, and you trace the wrong path."', '"A check valve passes fluid one way only. Misread any of these, and you trace the wrong path."'),
 ('"So we need a test that is fair. It must need the picture, give enough evidence to answer, have a proven answer, and offer real variety."',
  '"So a fair test needs the picture, enough evidence, a proven answer, and real variety."'),
 ('"Here is the idea. One seed goes into a factory."', '"Here is the idea: a seeded factory."'),
 ('"It first draws a plant as plain data: tanks, pipes, valves, and what state each valve is in."', '"It draws a plant as plain data first: tanks, pipes, valves and their states."'),
 ('"Then it renders that data as a P&ID picture."', '"Then it renders a P and ID picture."'),
 ('"Every answer is then proven three independent ways, before any model sees the question."', '"Every answer is proven three independent ways, before any model sees it."'),
 ('"Only then do we ask the models, score them strictly, and explain why they fail."', '"Only then do we ask models, score them strictly, and explain failures."'),
 ('"In the end you get a frozen question set, a findings report, and a training pack."', '"You get a frozen question set, a report, and a training pack."'),
 ('"First, the generator knows the answer, because it drew the plant as a graph in the first place."', '"First, the generator knows the answer, because it drew the plant as a graph."'),
 ('"Second, an independent solver computes it again, with a different algorithm."', '"Second, an independent solver recomputes it with a different algorithm."'),
 ('"Third, and most important, a pixel witness. It never sees the data. It reads only the picture, finds pipes, valves and dots, rebuilds the graph and solves again."',
  '"Third, a pixel witness. It never sees the data. It reads only the picture, rebuilds the graph, and solves again."'),
 ('All {va[\'all_checks\']} of our {total} tasks pass.', 'All {va[\'all_checks\']} of {total} pass.'),
 ('"Here is a twin pair. Same question: can feed from S one reach tank T two? In drawing A, valve V zero one is open, so the answer is yes."',
  '"A twin pair. Same question: can S one reach T two? In drawing A, valve V zero one is open, so yes."'),
 ('"In drawing B, we close that one valve, and the answer becomes no."', '"In drawing B we close that one valve, and the answer is no."'),
 ('"A model that ignores the picture must give the same answer twice, so it cannot get the pair right. This is how we catch guessing."',
  '"A model that ignores the picture must answer the same twice, so it cannot get the pair right. That is how we catch guessing."'),
 ('We also attack our own checker. We corrupt pictures on purpose: flip a valve, erase a dot, cut a pipe, swap a label. The witness caught',
  'We also attack our own checker: flip a valve, erase a dot, cut a pipe. The witness caught'),
 ('We rebuilt {va[\'rebuild_checked\']} tasks from their seeds, and every picture came out byte for byte identical. And {va[\'pytest_passed\']} automated tests pass.',
  '{va[\'rebuild_checked\']} tasks rebuilt from seeds came out byte for byte identical, and {va[\'pytest_passed\']} tests pass.'),
 ('And when we hand it the same diagram as extracted text, it reaches {pc(c3)} percent. So a large part of the failure is in reading the picture.',
  'Handed the diagram as text, it reaches {pc(c3)} percent. So much of the failure is in reading the picture.'),
 ('And with the diagram handed over as text, it reaches {pc(c3)} percent.', 'Handed the diagram as text, it reaches {pc(c3)} percent.'),
 ('On twin pairs, it answered both drawings correctly {pc(cl[\'pair\'])} percent of the time, and gave the same answer to both in {pc(cl[\'collapse\'])} percent.',
  'On twin pairs, it got both drawings right {pc(cl[\'pair\'])} percent of the time, and gave the same answer to both in {pc(cl[\'collapse\'])} percent.'),
 ('Accuracy depends on the skill. With the picture, {pretty(best)} reaches', 'With the picture, {pretty(best)} reaches'),
 ('while {pretty(worst)} reaches only {sk[worst][\'c1\']}.', 'but {pretty(worst)} only {sk[worst][\'c1\']}.'),
 ('"The numbers come from a modest number of tasks per cell, so we read the shape, not single points. Every figure here is recomputed from the stored responses."', 'None'),
 ('"Using it takes a handful of commands: generate, verify, self-test, ask the models, and write the report."', '"A handful of commands: generate, verify, self-test, ask the models, report."'),
 ('Every validated task is also a training environment. We export {N[\'product\'][\'envs\']} environments with a standalone reward function, and {N[\'product\'][\'sft\']} worked solutions.',
  'Every task is also a training environment: {N[\'product\'][\'envs\']} with a standalone reward, and {N[\'product\'][\'sft\']} worked solutions.'),
 ('"The reward never pays out for the planted decoy, the tempting wrong answer, so a model cannot learn the shortcut."', '"The reward never pays out for the decoy answer, so a model cannot learn the shortcut."'),
 ('"It is a plain, tested stack: Python, matplotlib, NumPy and NetworkX, all running on a laptop CPU."', '"A plain, tested stack: Python, matplotlib, NumPy and NetworkX, on a laptop CPU."'),
 ('"The model calls used a free-tier key, and every reply is cached, so total model spend was zero dollars."', '"Model calls used a free-tier key, and replies are cached, so model spend was zero dollars."'),
 ('"To be honest about the limits: only one model is scored on the full set, and it is a small, fast model on a free tier. So these findings describe that model, not every frontier model."',
  '"Honestly, only one model is scored on the full set: a small, fast, free-tier model. So these findings describe that model, not every frontier model."'),
 ('"So, back to the valve. A model cannot be trusted to read a plant diagram until we can prove, from the pixels, what the right answer is."',
  '"Back to the valve. A model cannot be trusted to read a plant diagram until we can prove, from the pixels, what the right answer is."'),
]
miss = 0
for a, b in R:
    if a not in s:
        print("MISSING:", a[:70]); miss += 1
        continue
    s = s.replace(a, b)
p.write_text(s, encoding="utf-8")
print("done, missing", miss)
