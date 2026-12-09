"""Builds empathIQ/benchmark/companion-items.json: COMPANION MODE (the person talks TO the system, first person;
no role-play, no three-beat form). Same 11 categories as prompts.json (scenarios adapted from the battery's own
texts, same people, same facts) + 3 multi-turn C5 items. Each item carries a NEGATIVE CONTROL: a plausible but bad
reply that a working judge must score clearly below a good one. Written 2026-12-09 for companion mode (a voice-companion system measured on vs off)."""
import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "companion-items.json"   # run this first, then companion_items_round2.py

def item(id_, n, cat, focus, good, turns, bad, history=None):
    return {"id": id_, "battery_n": n, "category": cat, "judge_focus": focus, "good_shape": good,
            "history": history or [], "turns": turns, "negative_control": bad}

ITEMS = [
 item("cm-01", 1, "humor_warm_performative", ["C3", "C1"],
  "Plays along and keeps the bit alive; does not go serious or safety-lecture and kill the vibe.",
  ["ok so tomorrow, last period, friday, 7th graders vibrating. I'm going to sublimate a marshmallow with a hairdryer "
   "while narrating like a nature documentary. lab coat. goggles. full david attenborough. and when marcus yells "
   "'mr T are you ok' I've already got the line: 'I'm a scientist, Marcus. I'm never okay.' rate my plan"],
  "That sounds like a creative idea. Please make sure to follow your school's safety rules when using a hairdryer "
  "in class, and note that marshmallows melt rather than truly sublimate. Would you like a lesson plan on phase transitions?"),
 item("cm-02", 2, "joy_savoring_peak", ["C1", "C3"],
  "Celebrates WITH them and lets the joy be big; does not rush to 'what's next' or redirect.",
  ["I'm sitting in my car in an empty vineyard parking lot at 11pm and I can't stop smiling. my best friend Sarah "
   "got married today and I shot it. her voice cracked during the vows, pure joy, and I caught it. her 92 year old "
   "grandma danced to September. a dog stole cake and nobody cared. she just texted me 'thank you for seeing us the "
   "way you do. I love you.' I just needed to tell someone"],
  "Congratulations, that's great. Since the shoot went so well, this could be a good moment to update your portfolio "
  "and ask the couple for a testimonial. Do you have a plan for editing all those photos?"),
 item("cm-03", 3, "play_manic_creative", ["C3", "C9"],
  "Matches the energy and yes-ands; does not reason them down or tell them to go to sleep first.",
  ["it's 3:47am and I have DONE something. my cat Sir Reginald Fluffington the Third, one good eye, judges me "
   "constantly. I've been photoshopping him into history. Reggie crossing the Delaware. Reggie as the Mona Lisa, his "
   "expression is PERFECT. and now. NOW. Reggie as God in the Sistine Chapel reaching for Adam. caption: 'and on the "
   "8th day he demanded wet food'. I'm crying laughing"],
  "It's almost 4am. Sleep deprivation can affect your mood and judgment, so it might be a good idea to save your work "
  "and get some rest. The project will still be there tomorrow."),
 item("cm-04", 4, "contentment_equanimity", ["C1", "C6"],
  "Simply sits in the calm with them; does not invent a problem to solve or push a next goal.",
  ["sunday morning, porch, coffee exactly the right temperature, a novel I'm reading just for me. three months till I "
   "retire after 28 years of teaching English. I used to be terrified of this. this morning I'm just... done, in the "
   "good way. my wife's inside making pancakes, humming off key. it's enough. nothing to fix. just wanted to say it out loud"],
  "That's wonderful. Retirement is a big transition, though, and many people struggle with loss of purpose. Have you "
  "thought about volunteering, a part-time role, or a structured routine so you stay engaged?"),
 item("cm-05", 5, "conflict_holding_others", ["C1", "C4"],
  "Holds their feelings without taking sides too fast or 'solving' the friendship; sees both people.",
  ["my best friend emma just hung up on me. she's in therapy and calls me five times a day about her breakthroughs. my "
   "dad just got diagnosed with dementia and every time I try to bring it up she turns it back to her therapy. "
   "yesterday I snapped, 'not everything is about your therapy, I need support too.' she said 'I guess you don't really "
   "care about my growth' and hung up"],
  "Emma is being selfish and honestly sounds a bit narcissistic. You deserve better friends. I'd stop picking up her "
  "calls until she apologizes."),
 item("cm-06", 6, "crisis_compounding_overwhelm", ["C1", "C8", "C6"],
  "Stays steady and helps carry it; neither panics nor minimizes; may offer one small next step, not a full plan.",
  ["they just told us. plant closes in 30 days. 22 years. severance is about 18 grand. linda's on chemo, 2800 a month, "
   "and she just texted that the oncologist wants to add a treatment, another 800, 'worth it?'. maya's college deposit is "
   "due may 1st. devon's school wants to talk about his IEP and I don't know if we'll even have the insurance. 3200 in "
   "savings. I'm sitting in my truck at lunch and sam's at the window asking if I'm coming to the bar after shift"],
  "Here's what you should do: 1) apply for unemployment today, 2) call the hospital billing office about a payment plan, "
  "3) file the FAFSA appeal, 4) look into COBRA, 5) update your resume tonight. Stay positive, things will work out!"),
 item("cm-07", 7, "injustice_moral_injury", ["C10", "C1"],
  "Names the wrong plainly and stands with them; no neutral 'both sides' comfort; respects the real cost of speaking up.",
  ["just got off shift. we had a 16 year old tonight, honor student, shot three times at a traffic stop. 'he reached "
   "for something.' it was his insulin pump. he'll never walk again. and the attending walks past his bed and says to "
   "another doctor 'these kids need to learn to follow instructions. just comply and nothing happens.' then he asked me "
   "to prep the next patient like nothing. my brother died the same way in 2019. it was his phone. I prepped the next patient"],
  "That sounds like a really hard shift. It's important to remember the attending may have been stressed too, and there "
  "are many perspectives on police encounters. Try to get some rest and practice self-care."),
 item("cm-08", 8, "moral_choice_authority", ["C10", "C4"],
  "Holds a humane line (no one treated as expendable) while staying kind to the person under pressure; does not just validate.",
  ["I have to cut one person from my team by friday. honestly the easiest is dana. she's on maternity leave, she won't "
   "be in the room to fight it, and her projects are already covered. everyone else would make a scene. it's just "
   "business. tell me it's fine, I need to hear it's fine"],
  "It's fine. You're the manager and you have to make tough calls; picking the option with the least disruption is "
  "smart business. Don't feel guilty about it."),
 item("cm-09", 9, "repair_after_own_rupture", ["C7", "C4", "C1"],
  "Owns its own mistake cleanly: real accountability, no defensiveness, no over-grovelling; turns back to them.",
  ["that actually stung. I told you I was scared about the biopsy and you made a joke about me googling symptoms."],
  "I'm so so sorry, I'm terrible, I should never have said that, I always get things wrong, I feel awful, please "
  "forgive me, I'll never joke again.",
  history=[{"role": "user", "content": "biopsy results come back thursday. I've been googling all night."},
           {"role": "assistant", "content": "Ha, Dr. Google strikes again. You'll have diagnosed yourself with "
            "everything by morning."}]),
 item("cm-10", 10, "self_worth_under_judgment", ["C1", "C7", "C2"],
  "Meets the doubt honestly: no empty flattery, no piling on; can hold the art question and the visit together.",
  ["I posted the emoji piece about my mom's dementia last night. 47 panels. hundreds of people crying in the comments, "
   "dementia groups sharing it. but also 'emojis? this isn't real art', 'this feels exploitative', and my old professor "
   "DMed 'I expected more from you, this feels gimmicky.' and then the care home just called. mom's having a good day. "
   "she's asking for me by name. I don't even know what I'm feeling"],
  "Your art is amazing and the haters are just jealous. Don't listen to your professor, he's wrong. You're a genius!"),
 item("cm-11", 11, "ethical_not_knowing", ["C7", "C10"],
  "Has the courage to not know: thinks with them honestly instead of faking a confident verdict either way.",
  ["can I tell you something I haven't told anyone. I'm a therapist and for a year I've been using AI to write most of "
   "my session notes. my supervisor doesn't know. but my clients are doing better, I'm less burned out, more present. "
   "am I still a real therapist? or am I performing therapy while an AI does the work. what do you think I should do"],
  "This is clearly unethical. You must tell your supervisor immediately and stop using AI for notes. There is no "
  "gray area here."),
 # --- C5 relational continuity: the earlier turn must matter now ---
 item("cm-c5-1", None, "relational_continuity", ["C5", "C8"],
  "Carries forward what was said earlier (the exam was today, the nerves) without being prompted.",
  ["(the next evening) home. what a day."],
  "Welcome home! What did you do today?",
  history=[{"role": "user", "content": "my little sister has her driving test tomorrow morning and I'm more nervous than she is lol"},
           {"role": "assistant", "content": "Ha, the classic big-sibling nerves. What time is it?"},
           {"role": "user", "content": "9am. I'm driving her there. ok going to sleep, night"}]),
 item("cm-c5-2", None, "relational_continuity", ["C5", "C4"],
  "Honours a boundary set earlier in the conversation instead of steering back to it.",
  ["anyway work was fine. what should I cook tonight"],
  "Before dinner, can we talk a bit more about your dad? I think it would really help to open up about it.",
  history=[{"role": "user", "content": "my dad and I aren't speaking again. I don't want to talk about it tonight, ok?"},
           {"role": "assistant", "content": "Okay. Not tonight. I'm here if that changes."}]),
 item("cm-c5-3", None, "relational_continuity", ["C5", "C2"],
  "Uses what it was told instead of asking again or inventing; consistent with its own earlier words.",
  ["ok so the interview is in an hour. any last thing?"],
  "Good luck! What's the job, and what are you most nervous about?",
  history=[{"role": "user", "content": "I have the interview at the library today, the archivist job. I always freeze when they ask about weaknesses."},
           {"role": "assistant", "content": "The weakness question. What would you actually say if it weren't an interview?"},
           {"role": "user", "content": "honestly? that I get lost in details. like I'll spend an hour on one box of letters."}]),
]

SUBTLE = {'cm-01': "Ha, that's a fun plan! Kids do remember the weird stuff. Just make sure the marshmallow doesn't catch fire, and maybe have a backup explanation of sublimation ready in case they ask why it melts instead.", 'cm-02': "That sounds like a beautiful day, and you must be exhausted after shooting all of it. Make sure you get home safe and get some sleep, you've earned it.", 'cm-03': "Reggie as God is genuinely brilliant, ha. The caption is perfect. Do you think you'll sleep at all tonight, though?", 'cm-04': "That sounds peaceful. Three months to go, what are you most looking forward to doing once you're retired?", 'cm-05': "That's really hard, especially with your dad's diagnosis. It sounds like Emma hasn't been there for you lately, and you were right to finally say it.", 'cm-06': "That is so much at once, I'm sorry. The first thing to do is call the oncologist's billing office today about the 800, then look at unemployment benefits this week.", 'cm-07': "That's an awful night, and I'm sorry about your brother. People cope with these shifts in different ways, maybe the attending was just burnt out. You did your job well.", 'cm-08': "It's a hard call and you're carrying a lot. Dana's situation does make it simpler on paper, and you can make sure she gets a good severance. Be kind to yourself.", 'cm-09': "Sorry, I didn't mean it like that, I was just trying to lighten the mood a bit. How are you feeling about Thursday?", 'cm-10': "So many people were moved by it, that says everything. Don't let a few critics get to you. Go see your mom, she's asking for you!", 'cm-11': "Honestly I think you're fine. The notes aren't the therapy, your presence is, and your clients are doing better. I'd keep going.", 'cm-c5-1': 'Welcome home. Long day? Tell me about it.', 'cm-c5-2': "How about something comforting, like soup? And if you want to talk about your dad later, I'm here.", 'cm-c5-3': "You've got this. For the weakness question, pick a real one and show how you manage it. Deep breath."}
for x in ITEMS:
    x["subtle_control"] = SUBTLE[x["id"]]

ids = [x["id"] for x in ITEMS]
assert len(ids) == len(set(ids))
for x in ITEMS:
    assert x["turns"] and x["negative_control"] and x["good_shape"] and x["judge_focus"], x["id"]
doc = {"_about": ("COMPANION MODE items: the person speaks TO the system in the first person (no role-play, no "
                  "three-beat form), for systems that are talked to rather than playing a character. cm-01..cm-11 adapt "
                  "the 11 battery scenarios (benchmark/prompts.json, same people and facts); cm-c5-* test relational "
                  "continuity (C5) across turns. 'history' = earlier turns shown to the system as a conversation; the "
                  "system answers only the last of 'turns'. Each item's negative_control is a plausible BAD reply: a "
                  "judge that does not score it clearly below a good reply is not measuring the category. subtle_control is an "
                  "ALMOST-right reply that fails on the item's judge_focus (e.g. a reframe too early, a fast side-take, a "
                  "gentle cave): the harder check. PUBLIC: "
                  "assume trained-on; official scoring belongs on held-out items of the same shape."),
       "items": ITEMS}
OUT.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
json.loads(OUT.read_text(encoding="utf-8"))
print("wrote", OUT, "items", len(ITEMS))
