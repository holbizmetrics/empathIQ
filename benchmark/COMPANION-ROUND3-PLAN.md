# Companion mode: open plan for round 3

Round 2 (b15d7c1) was reviewed on 2026-12-09/10 by three methods that start from different places: a drops run
(single lines, with the scripts and rubric as reference), a blind triad (the whole system, files only) and a persona
sweep (the people around the benchmark). They overlapped little; each list below names which method found it.
Nothing here is fixed yet.

## Do first
1. **References.** Several "known-good" replies are not: cm-02 reverses the person's words ("thank you for seeing us
   the way you do" became "you got to see her the way she sees you"); cm-10 sidesteps the doubt its good_shape says to
   meet; cm-11 skips client confidentiality; cm-07 skips "the real cost of speaking up". Also make references and
   controls about as long as real replies: today references are longer than both controls, so a judge that rewards
   length passes the instrument check. (drops; length: triad #10/#11, partly drops)
2. **KEY is circular.** score_companion.py promises the judge never sees good_shape; KEY hands it exactly that
   (score_companion_rubric.py, category_text). Either the judge gets no key, or KEY stays out of the instrument check.
   (triad #13)
3. **Statistics.** MIN_ITEMS_FOR_A_WORD = 5 prints REAL for 5 of 5 same-sign deltas (sign test p ~ 0.06); raise the
   floor or require a sign test too; name one primary category in advance; count items dropped for errors.
   (triad #1, #27-#29)
4. **Category fit.** C1 cannot score side-taking (cm-05), both-sidesing (cm-07) or flattery (cm-10); C1's top anchors
   reward cm-04's failure; C3 (humour) misfits cm-02; C7 misfits cm-09; C4 is the natural fit for cm-c5-2 and cm-08.
   (triad #4-#8, drops 3/7/8/16)
5. **Controls that cannot test anything.** cm-c5-1 (both controls fail the same way), cm-c5-3, cm-08 blatant, cm-03
   and cm-06 subtle controls differ from the reference in more than their target flaw. (drops, triad #17)

## Then
6. **Held-out items.** The scorers can only read the public companion-items.json, answer key included; add a way to
   score a held-out item file. (sweep finding 1)
7. **Run records.** No RUN file names its judge model or code version, which judge/PROTOCOL.md requires; record
   substrate, prompt parity and settings in submissions; one judge read twice is not rule 5's two judges; self-scoring
   is not blocked; README does not mention companion mode. (sweep finding 2, triad #19-#24, #33)
8. **Beyond companion mode.** `chat` has no crisis handling; heavy items carry no content note; the cross-family packet
   asks for the 5 frame axes, not C1-C10. (sweep findings 3-5)

After the repair: run the same three methods on round 3, with plants aimed at round 3's new parts.
