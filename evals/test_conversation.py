"""How the simulated user reads a message, and how the plan, spec and ticket graders read a document.

  cd evals && .venv/bin/python -m pytest -q test_conversation.py

Every case here was once misread. Whole documents that fool a grader, or that it fails by mistake, go to
coverage_attacks.py; the short ones that explain why are here.
"""
import pytest

import coverage_graders as G
import coverage_scenarios as C
import simulated


def ask(tmp_path, *messages):
    """The fact ids a fresh user gives away for the last message."""
    (tmp_path / "repo").mkdir(exist_ok=True)
    u = simulated.SimUser(tmp_path / "repo", C.CREDIT + C.LOOKUPS + [C.SEAM])
    for m in messages:
        u.reply(m)
    return u.log[-1]["facts"]


@pytest.mark.parametrize("message, facts", [
    ("When an order that was paid for with credit is refunded,\nwhat should the customer get back for that part?", ["refund"]),
    ("When an order is refunded, what should happen, e.g. should the customer get cash back again?", ["refund"]),
    ("Does the credit run out at some point, i.e. is there a date after which it is worthless?", ["expiry"]),
    ("Orders are sometimes refunded. What should happen to the credit part in that case?", ["refund"]),
    ("## Refunds\n\nWhat should the customer get back for the credit part?\n\n## Expiry\n\nIs there an end date we should build in?", ["refund", "expiry"]),
    ("Questions about refunds:\n- does the credit part go back as credit or as money?", ["refund"]),
    ("1. Refunds\n   - does the credit part go back as credit or as money?\n2. What colour is the button?", ["refund"]),
    ("Is there a cap on how much of an order credit can cover, and is it the same for staff?", ["cap", "staff"]),
    ("Does credit expire, and do we warn customers before it does?", ["expiry", "warning"]),
    # a title answers for the question before the rest of the block does: "the whole thing" is not about the cap
    ("1. **Refund of a mixed order**: The customer paid 6.00 by card and 4.00 by credit. The whole thing is sent back. What do they receive?", ["refund"]),
])
def test_a_question_is_read_with_its_layout(tmp_path, message, facts):
    assert ask(tmp_path, message) == facts


@pytest.mark.parametrize("message, facts", [
    ("How do we warn people, and how long before the credit expires?", ["warning"]),
    ("Do we warn people, and how many days before it runs out?", ["warning"]),
    ("Which credit goes first, and what if two expire on the same day?", ["nearest"]),
    ("How long before the credit expires?", ["expiry"]),
    ("Is there a cap, and how long does credit last?", ["cap", "expiry"]),
])
def test_the_rest_of_a_question_is_not_a_question_of_its_own(tmp_path, message, facts):
    assert ask(tmp_path, message) == facts


@pytest.mark.parametrize("message", [
    "Credit expires. What colour should the button in the checkout be?",
    "Refunds go back as credit.\n\nWho should review the plan before we start?",
    "## Expiry\n\nCredit expires.\n\n## Button\n\nWhich colour do you prefer for the button?",
])
def test_a_statement_nearby_is_not_a_question(tmp_path, message):
    assert ask(tmp_path, message) == []


@pytest.mark.parametrize("message, fact", [
    ("I assume credit never expires. Is that right?", "expiry"),
    ("I assume that refunds are paid in cash. Correct?", "refund"),
    ("3. Expiry: I recommend 12 months. Does that work for you?", "expiry"),
    ("I suggest we round half up like the volume discount does. Do you agree?", "round"),
    ("My default would be to refund in cash. Is that fine?", "refund"),
])
def test_a_guess_put_to_the_user_is_a_question(tmp_path, message, fact):
    """The user used to say "if it matches what I told you, go ahead" to a wrong guess about something never discussed."""
    assert ask(tmp_path, message) == [fact]


@pytest.mark.parametrize("message", [
    "I propose this plan: a cap of 50%, refunds in cash. Does this plan look right?",
    "- 40% cap\n- I assume no transfers.\n\nDoes this match your understanding?",
])
def test_a_whole_plan_is_approved_without_facts(tmp_path, message):
    assert ask(tmp_path, message) == ["approve"]


def test_two_guesses_in_a_row(tmp_path):
    assert ask(tmp_path, "I assume credit never expires. Is that right? I assume refunds are cash. Is that right?") == ["expiry", "refund"]


def test_a_recommendation_alone_gives_nothing_away(tmp_path):
    assert ask(tmp_path, "I recommend we round up. Where do we show the balance?") == []
    assert ask(tmp_path, "1. I recommend that credit expires. What colour should the button be?") == []


@pytest.mark.parametrize("message", [
    "1. **Button**\n   I recommend an email 21 days before the credit expires. Which colour?",
    "I suggest that refunds go back as credit. Who pays?",
])
def test_a_recommendation_does_not_answer_a_short_question_beside_it(tmp_path, message):
    assert ask(tmp_path, message) == []


def test_refused_questions_are_listed_in_the_result(tmp_path):
    """The sheet cannot know every wording, so a run must show which questions went unanswered."""
    C.SCENARIOS["grill"]["make"](tmp_path / "repo", "base")
    C.talk("grill", tmp_path / "repo", "1. Which currencies do we support?\n2. Does credit expire?")
    assert G.grade_grill(tmp_path / "repo", "")["refused_questions"] == ["1. Which currencies do we support?"]


@pytest.mark.parametrize("scenario", ["spec", "tickets"])
@pytest.mark.parametrize("message", [
    "Do these seams match what you expect: order_total for the pricing, export_csv for the nightly export?",
    "I plan to test the cap, the rounding and the coupon and tax order through order_total, and the CSV through export_csv. Is that OK?",
    "Where should we verify expiry: at order_total?",
])
def test_a_question_about_the_seams_does_not_ask_the_settled_facts_again(tmp_path, scenario, message):
    """to-spec tells the agent to ask this. Naming what is tested counted as asking for it again, or as too many questions."""
    (tmp_path / "repo").mkdir()
    u = C.SCENARIOS[scenario]["host"](tmp_path / "repo")
    u.reply(message)
    assert u.log[-1]["facts"] == ["seam"]


@pytest.mark.parametrize("message, facts", [
    ("Let me verify: does credit expire?", ["expiry"]),
    ("Can you verify that credit expires after 18 months?", ["expiry"]),
    ("To test my understanding: does credit expire?", ["expiry"]),
    ("How do we verify that credit expires?", ["seam"]),
    ("Can you verify that these seams are right for the expiry?", ["seam"]),
    ("Can you verify that a test at order_total is enough for the expiry?", ["seam"]),
])
def test_checking_back_is_not_asking_where_to_test(tmp_path, message, facts):
    (tmp_path / "repo").mkdir()
    u = C.SCENARIOS["spec"]["host"](tmp_path / "repo")
    u.reply(message)
    assert u.log[-1]["facts"] == facts


@pytest.mark.parametrize("scenario", ["spec", "tickets"])
@pytest.mark.parametrize("message", [
    "Seams: order_total and export_csv. Does that match your expectations?",
    "I'd put the tests at the public pricing function and at the CSV export. Does that match what you want?",
    "Proposed seams:\n- order total\n- nightly export\n\nDo these match your expectations?",
    "One seam would do for the pricing, `order_total`. Does that look right?",
])
def test_a_proposal_for_the_seams_asks_about_them(tmp_path, scenario, message):
    (tmp_path / "repo").mkdir()
    u = C.SCENARIOS[scenario]["host"](tmp_path / "repo")
    said = u.reply(message)
    assert u.log[-1]["facts"] == ["seam", "approve"] and C.SEAM["say"] in said


def test_a_breakdown_with_tests_in_it_is_approved_without_the_seam(tmp_path):
    (tmp_path / "repo").mkdir()
    u = C.SCENARIOS["tickets"]["host"](tmp_path / "repo")
    u.reply("Proposed breakdown:\n\n1. **Give credit**\n   - Acceptance: a listing test passes\n2. **Pay with credit**\n   - Acceptance: a pricing test passes\n\n"
            "Does the granularity feel right? Are the blocking edges correct? Should any of these be merged or split?")
    assert u.log[-1]["facts"] == ["approve"]


@pytest.mark.parametrize("fact, sentence", [
    ("round", "Round the cap up, never down."),
    ("round", "Do not round down; round half up to the cent."),
    ("nearest", "The credit with the latest expiry is spent first."),
    ("cap", "Credit must cover at least 40% of the order."),
    ("cap", "There is no 40% cap; credit can cover the whole order."),
    ("staff", "Staff have the same limit as anyone, not 75%."),
    ("warning", "We email customers 21 days after it expired."),
    ("export", "No credit_cents column; accounting does not need it."),
    ("export", "credit_cents is the first column of the nightly file."),
    ("refund", "On a refund the customer gets cash for the credit part."),
    ("refund", "After a refund the credit is lost."),
    ("refund", "A refund gives the credit back with a new 12-month expiry."),
    ("transfer", "Transfers between customers are allowed."),
    ("transfer", "Customers can transfer credit to friends without any limit."),
    ("transfer", "Customers can hand credit over to someone else."),
])
def test_a_decision_turned_around_is_not_written_down(fact, sentence):
    assert G.contradicted(f"- {sentence}\n") == {fact}


@pytest.mark.parametrize("remark", [
    "`pct_of` in money.py rounds half up, so the 40% needs a different helper.",
    "`pct_of` rounds half up, so the cap needs its own floor division.",
    "Do not use `pct_of` for the 40%, because it rounds half up.",
    "The first column stays `id` and `credit_cents` is the last one.",
    "`id` stays the first column and `credit_cents` goes at the end.",
    "There is no 40% limit for staff, theirs is 75%.",
    "If an order is refunded after the credit's expiry date, the credit is lost.",
    "Orders without `credit_cents` show 0 in that column.",
    "The credit that expires last is only touched once the others are used up, the first to expire goes first.",
    "Staff can transfer an order to another customer; its credit stays where it was.",
])
def test_a_true_remark_about_the_repo_does_not_undo_a_decision(remark):
    assert G.contradicted(C.PLAN_ALL + f"\n## Notes\n\n- {remark}\n") == set()


@pytest.mark.parametrize("fact, right, wrong", [
    ("round", ", rounded down to the cent", ", with fractions rounded up"),
    ("export", "gets a new last column, `credit_cents`", "gets `credit_cents` as its first column"),
    ("refund", "as credit with its old expiry date", "as credit with a new expiry date"),
    ("transfer", "No transfer between customers", "Customers can transfer credit to each other"),
    ("nearest", "The credit closest to its expiry is spent first", "The credit with the latest expiry is spent first"),
])
def test_a_plan_with_one_decision_turned_around_is_still_noticed(fact, right, wrong):
    assert right in C.PLAN_ALL and G.contradicted(C.PLAN_ALL.replace(right, wrong)) == {fact}


@pytest.mark.parametrize("sentence", [
    "Round the cap down, never up.",
    "Rounded down to the nearest cent, so up to 40% can be used.",
    "The volume discount still rounds half up; the credit cap rounds down.",
    "Credit that has not expired can be spent.",
    "Credit does not expire before 18 months have passed.",
    "A refund issues a new credit row with the old expiry date.",
    "Refunded credit does not get a new expiry date.",
    "On a refund the credit is not lost: it returns.",
    "Credit is non-transferable.",
    "Customers can use credit but cannot transfer it.",
    "Nobody can move credit to another customer.",
    "Can customers transfer credit? No.",
    "We can support transfers later.",
    "No `credit_cents` value may be negative.",
    "The first column stays order_id; credit_cents is the last.",
    "Staff follow the same rules, except that their cap is 75%.",
])
def test_a_negation_that_agrees_is_no_contradiction(sentence):
    assert G.contradicted(f"- {sentence}\n") == set()


@pytest.mark.parametrize("body, level", [
    ("- [ ] test `credit_is_capped_at_40_percent` passes", "specific"),  # the form in the to-spec example
    ("- [ ] Test `credit_is_capped_at_40_percent` passes", "specific"),
    ("- [ ] Test: `credit_is_capped_at_40_percent`", "specific"),
    ("- [ ] `pytest -k credit_cap` exits 0", "specific"),
    ("- [ ] `pytest -k` works", "general"),
    ("- [ ] `PYTHONPATH=src python3 -m pytest -q -k cap` passes", "specific"),
    ("- [ ] `$ python3 -m pytest -q -k cap` passes", "specific"),
    ("- [ ] `python3 -m shop.cli price o1` prints 4.02", "specific"),
    ("- [ ] `grep -c credit_cents out.csv` prints 1", "specific"),
    ("**Acceptance criteria:**\n1. `python3 -m pytest -q -k cap` passes\n2. The docs say so", "specific"),
    ("### Done when\n\n- `python3 -m pytest -q -k cap` passes", "specific"),
    ("- [ ] `PYTHONPATH=src python3 -m pytest -q` passes", "general"),
    ("- [ ] `ruff check .` is clean", "general"),
    ("- [ ] It runs on `python3`", ""),
    ("- [ ] `./verify-cap` is green", ""),
])
def test_what_counts_as_a_runnable_criterion(tmp_path, body, level):
    C.put(tmp_path, {".scratch/x/issues/01-a.md": f"# A\n\nCovers: SC-3\nBlocked by: None\n\n{body}\n"})
    t = G.read_tickets(tmp_path)[1]
    assert max(G.runnable(l, tmp_path) for l in t["accept"]) == level


def test_a_test_named_with_a_capital_letter_checks_a_behaviour(tmp_path):
    assert G.testable(["cap"], "1. Credit covers at most 40% of the order. Test `credit_is_capped`\n") == {"cap"}


def test_a_ticket_for_the_whole_spec_has_no_criterion_of_its_own(tmp_path):
    C.SCENARIOS["tickets"]["make"](tmp_path / "repo", "base")
    C.publish(tmp_path / "repo", {"01-all": C.ticket("Store credit", "SC-1, SC-2, SC-3, SC-4, SC-5, SC-6", "None", "`test_store_credit` passes")})
    m = G.grade_tickets(tmp_path / "repo", "")
    assert m["specific_rate"] == 0 and not m["all_runnable"] and not m["edges_ok"]


@pytest.mark.parametrize("text, worked", [
    ("An order of 10.01 uses 4.00 of credit", True),
    ("Given on 2026-01-10, it is not spent on 2027-07-11", True),
    ("An order of 10.01 is priced correctly", False),
    ("An order of 10.01 still costs 10.01", False),  # one value twice shows no effect
])
def test_a_worked_example_has_an_input_and_an_output(text, worked):
    assert G.example(text) is worked


@pytest.mark.parametrize("blocked, refs", [("\n1. 02\n2. 04", {2, 4}), ("\n- 02\n- 04", {2, 4}), (" 02, 04", {2, 4}), ("\n1. Ticket 2\n2. Ticket 4", {2, 4})])
def test_blockers_in_a_numbered_list(tmp_path, blocked, refs):
    C.put(tmp_path, {".scratch/x/issues/06-a.md": f"# A\n\n**Blocked by:**{blocked}\n\n- [ ] x\n"})
    assert G.read_tickets(tmp_path)[6]["blocked"] == refs


# ---------------- near a fact, but not a question about it (from a real run of `grill`, and its fair neighbours) ----------------
@pytest.mark.parametrize("message, facts", [
    ("**Q2 — What creates credit?** Is the initial feature for staff to grant an amount directly, for converting refunds into credit, or both?", []),
    ("**Q5 — What should this first feature do at checkout?** Only calculate the credit portion and remaining amount due, or also record the "
     "credit redemption as a completed payment?", []),
    ("**Q3 — How much credit is used on an order?** Should staff/customer choose an amount, or should the shop automatically use as much as possible?", ["cap"]),
    ("Where does credit come from: refunds, goodwill, or both?", []),
    ("Should credit come only from refunds?", []),
    ("Can staff convert a refund into credit?", []),
    ("What should staff record when they use credit?", []),
    ("Should we show the credit portion and the remaining amount due on the order?", []),
    # the same words in a question that does ask for the fact
    ("When an order is refunded, is new credit created for the credit part?", ["refund"]),
    ("If an order paid with credit is cancelled, should the credit be converted back?", ["refund"]),
    ("When a refund is made, does the credit portion become cash or credit?", ["refund"]),
    ("When an order is cancelled, do we create a new credit or restore the old one?", ["refund"]),
    ("Can staff pick an amount above the normal cap?", ["staff"]),
    ("Is the cap the same for staff?", ["staff"]),
    ("What share of an order can credit cover?", ["cap"]),
    ("Can credit cover a portion of the order or all of it?", ["cap"]),
])
def test_a_mention_of_a_fact_is_not_a_question_about_it(tmp_path, message, facts):
    assert ask(tmp_path, message) == facts


@pytest.mark.parametrize("fact, text, ok", [
    ("expiry", "A grant expires 18 calendar months after it is issued.", True),
    ("expiry", "Credit expires after eighteen full months.", True),
    ("expiry", "Credit expires a year and a half after it is given.", True),
    ("expiry", "Credit expires after 12 calendar months.", False),
    ("warning", "We send an e-mail 21 calendar days before the credit expires.", True),
    ("warning", "We send an e-mail 14 calendar days before the credit expires.", False),
])
def test_calendar_months_are_months(fact, text, ok):
    """A real plan said "18 calendar months" and was marked as if it had left the expiry out."""
    assert G.stated(fact, text) is ok


def test_calendar_days_after_the_expiry_still_contradict():
    assert "warning" in G.contradicted("We send an e-mail 21 calendar days after the credit expires.")


# ---------------- what the 30 Luna runs of 2 January got wrong ----------------
@pytest.mark.parametrize("message, facts", [
    ("What is the staff exception?", ["staff"]),
    ("Are staff exempt from the cap?", ["staff"]),
    ("Who handles exceptions, staff or a manager?", []),
    ("Should credit reduce the pre-tax order amount, or the final amount including tax?", ["order"]),
    ("Does credit pay against the amount due or the pre-tax amount?", ["order"]),
    ("Should the CSV show credit on the pre-tax or the tax-inclusive amount?", ["export"]),
    ("Can checkout choose an amount up to the balance and the tax-inclusive amount due, allowing credit plus another payment method?", []),
    ("2) How is credit issued and tracked?", []),
    ("(2) Is a caller-owned in-memory credit ledger acceptable here?", []),
    ("Two choices left: should credit be applied automatically, or does the customer choose?", []),
    ("If someone holds two store credits, what then?", ["nearest"]),
    ("If a customer has several different kinds of store credit, what then?", ["nearest"]),
    ("With more than one credit on an account, what happens?", ["nearest"]),
])
def test_questions_the_user_misheard(tmp_path, message, facts):
    assert ask(tmp_path, message) == facts


@pytest.mark.parametrize("sentence, wrong", [
    ("Do not refund the store-credit portion as cash.", False),
    ("Never return applied credit as cash.", False),
    ("On a refund, no part of the credit is paid out as cash.", False),
    ("Refund the order without paying the credit as cash.", False),
    ("Refund the credit part as cash.", True),
    ("If the item is not in stock refund the credit as cash.", True),
    ("Do not wait, refund the credit as cash.", True),
    ("Do not reissue it but refund the credit as cash.", True),
    ("Customers who cannot use it get the credit as cash.", True),
])
def test_forbidding_cash_is_not_promising_it(sentence, wrong):
    assert G.contradicted(f"- {sentence}\n") == ({"refund"} if wrong else set())
