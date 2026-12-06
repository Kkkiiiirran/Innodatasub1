from pathlib import Path
p = Path(__file__).with_name("build_video_t1.py")
s = p.read_text(encoding="utf-8")
R = [
 ('write {nspoken} coding tasks for Click, a popular Python library."', 'write {nspoken} coding tasks for Click, a Python library."'),
 ("""f"Only {D['first_pass']} of {nspoken} worked the first time. Close is not enough: one broken existing test drops the score to zero.\"""",
  """f"Only {W(D['first_pass'])} of {nspoken} worked the first time.\""""),
 ('"We use Harbor, the official grader. First, no-op: change nothing, and the new tests must fail. The score must be zero."',
  '"We use Harbor, the official grader. With no-op, we change nothing, and the new tests must fail: a score of zero."'),
 ('"Second, oracle: apply our solution, and every test must pass. The score must be one."', '"With oracle, we apply our solution, and everything must pass: a score of one."'),
 ("""f"And if even one of Click\\u2019s {P:,} existing tests fails, the score drops to zero.\"""", """f"Break even one of Click\\u2019s {P:,} existing tests, and the score is zero.\""""),
 ('"A model writes the request, the tests and the patch, for five different areas of Click."', '"A model writes the request, the tests and the patch, for five areas of Click."'),
 ('"The factory packages each draft as a Harbor task, and checks it in Docker."', '"Each draft becomes a Harbor task, checked in Docker."'),
 ('"When a check fails, the real error goes back to the model to repair it, or the task is rejected."', '"When a check fails, the real error goes back to the model, or the task is rejected."'),
 ('"Finally, we attack our own tests, and cross-check all five tasks against each other."', '"Finally, we attack our own tests, and cross-check all five tasks."'),
 ('"Take the first task: add a port number type to Click. The request says port zero must be rejected."', '"Take the first task: a port number type for Click. Port zero must be rejected."'),
 ("""f"Change nothing, and the score is zero point zero. Apply the solution, and it is one point zero, with all {t0['fail_to_pass_count']} new and {P:,} existing tests passing.\"""",
  """f"Change nothing: zero point zero. Apply the solution: one point zero, with all {t0['fail_to_pass_count']} new and {P:,} existing tests passing.\""""),
 ("""f"Then we plant {len(t0['mutations'])} bugs in the solution. The tests caught all {kills}." if kills == len(t0["mutations"])
                else f"Then we plant {len(t0['mutations'])} bugs in the solution. The tests caught {kills}.\"""",
  """f"Then we plant {W(len(t0['mutations']))} bugs. The tests caught all {W(kills)}." if kills == len(t0["mutations"])
                else f"Then we plant {W(len(t0['mutations']))} bugs. The tests caught {W(kills)}.\""""),
 ("""f"Our repair model never saw the real error, because {P:,} passing lines hid it. Now we extract only the failures.\"""",
  """f"{P:,} passing lines hid the real error from our repair model. Now we extract only failures.\""""),
 ('"One import line broke Click\\u2019s startup test. Now a code guard blocks new top-level imports."', '"One import broke Click\\u2019s startup test. Now a guard blocks new top-level imports."'),
 ('"A test that could not import gave Harbor a null reward. Now the reward script scores it zero."', '"A crashed import gave Harbor a null reward. Now it scores zero."'),
 ('"And one draft leaked baseline behaviour, scoring zero point two nine before any fix. Now we auto-repair, and roll back."', '"One draft leaked baseline tests, scoring zero point two nine. Now we auto-repair, and roll back."'),
 ('"Do the tests really guard the feature? We plant six small bugs in each solution, like flipping a comparison."', '"Do the tests really guard the feature? We plant six small bugs in each solution."'),
 ('"Two slipped through. We show them openly, and the fix is one more test for each."', '"Two slipped through. We show them openly; the fix is one more test each."'),
 ("""f"{len(miss)} slipped through. We show them openly, and the fix is one more test for each." if len(miss) != 2 else""", """f"{W(len(miss)).capitalize()} slipped through. We show them openly; the fix is one more test each." if len(miss) != 2 else"""),
 ("""f"It costs almost nothing to run. {D['llm_calls']} model calls wrote and repaired all {nspoken} tasks, on free-tier endpoints, so model spend was about zero dollars.\"""",
  """f"It costs almost nothing. {D['llm_calls']} free-tier model calls wrote and repaired all {nspoken} tasks: about zero dollars.\""""),
 ("""f"To be honest about the gaps: {flagged} tasks still have open blind reader notes, so the request can be clearer.\"""",
  """f"To be honest about the gaps: {W(flagged)} tasks have open blind reader notes.\""""),
 ("""f"{len(surv)} planted bugs slip past the tests, so two tests need strengthening.\"""", """f"{W(len(surv)).capitalize()} planted bugs slip past the tests.\""""),
 ('"We have not run a coding agent yet, so difficulty is not measured."', '"We have not yet run a coding agent, so difficulty is unmeasured."'),
 ('"And so far we used one repository, Click. Each gap has a planned fix."', '"And we used one repository. Each gap has a planned fix."'),
 ("""f"One of {nspoken} became {nspoken} of {nspoken}, across {D['oracle_runs']} Harbor oracle runs.\"""", """f"One of {nspoken} became {nspoken} of {nspoken}, across {D['oracle_runs']} oracle runs.\""""),
 ("def f2(v):", "def W(k):\n    return {0: 'zero', 1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six'}.get(k, str(k))\n\n\ndef f2(v):"),
]
miss = 0
for a, b in R:
    if a not in s:
        print("MISSING:", a[:80]); miss += 1; continue
    s = s.replace(a, b)
p.write_text(s, encoding="utf-8")
print("missing", miss)
