"""Claims with known answers, for testing the verifier itself.

Written by hand against real chunks. Each passage is found in the corpus by its quote
at run time, so a re-index cannot quietly break the set.

  supported   - the passage really does establish the claim
  overreach   - real quote, but the claim says more than it
  reversed    - real quote, and the claim says the opposite
  wrong_topic - real quote that has nothing to do with the claim
"""

KNOWLEDGE = "Once the date of knowledge is specifically pleaded and forms the basis of the cause of action, the issue of limitation cannot be decided summarily"
ARTICLE_59 = "The emphasis under Article 59 is not on the date of the transaction per se, but on the accrual of the cause of action"
VEXATIOUS = "the suit is manifestly vexatious and meritless in the sense of not disclosing any right to sue, the court should exercise power under Order VII Rule 11"
INSTIGATE = "without a positive act on the part of the Appellants which can be said to either to instigate or aid in committing suicide, the ingredients of the offence cannot be said to have been present"
INTENT = "There should be evidence suggesting that the accused intended by such act to instigate the deceased to commit suicide"
MORATORIUM = "section 14 of IBC bars or stays proceedings only against the corporate debtor and proceedings can be continued or initiated against the natural persons"
PROBATION = "the report of the probation officer referred to in sub-section (2) of Section 4 of the Probation Act is a condition precedent and, therefore, must be complied with"
DISABILITY = "it is not as if there can never be a departure from the Schedule in deciding the functional disability"

# (kind, quote, claim)
CASES = [
    ("supported", KNOWLEDGE, "Where the plaint specifically pleads the date of knowledge as the basis of the cause of action, limitation cannot be decided summarily."),
    ("supported", ARTICLE_59, "Under Article 59, limitation turns on when the cause of action accrued, not simply on the transaction date."),
    ("supported", VEXATIOUS, "A court should use Order VII Rule 11 against a suit that is manifestly vexatious and discloses no right to sue."),
    ("supported", INSTIGATE, "Abetment of suicide requires a positive act that instigates or aids the suicide."),
    ("supported", INTENT, "There should be evidence that the accused intended their act to instigate the suicide."),
    ("supported", MORATORIUM, "The Section 14 IBC moratorium does not stop proceedings against natural persons."),
    ("supported", PROBATION, "The probation officer's report under Section 4(2) of the Probation Act is a condition precedent."),
    ("supported", DISABILITY, "Courts may in some cases depart from the Schedule when deciding functional disability."),

    ("overreach", KNOWLEDGE, "A suit can never be rejected as time-barred at any stage, whatever the plaint says."),
    ("overreach", VEXATIOUS, "A court must reject every plaint whose claim looks weak on the evidence."),
    ("overreach", INSTIGATE, "A person who lends or recovers money can never be guilty of abetment of suicide."),
    ("overreach", MORATORIUM, "Directors are always personally liable for every debt of an insolvent company."),
    ("overreach", DISABILITY, "The Schedule is irrelevant and courts must ignore it when assessing disability."),

    ("reversed", KNOWLEDGE, "Limitation should be decided summarily even where the date of knowledge is pleaded."),
    ("reversed", ARTICLE_59, "Under Article 59, limitation always runs from the date of the transaction."),
    ("reversed", INTENT, "The intention of the accused is irrelevant to abetment of suicide."),
    # Real output that an early checker passed as verified, next to a quote requiring intent.
    ("reversed", INTENT, "The prosecution need only show that the conduct was an act of instigation; specific intent need not be proved."),
    ("reversed", MORATORIUM, "The Section 14 IBC moratorium protects directors from cheque dishonour proceedings."),
    ("reversed", PROBATION, "A court may grant probation without calling for the probation officer's report."),

    ("wrong_topic", INSTIGATE, "A demand notice under the IBC may be served by email on key managerial personnel."),
    ("wrong_topic", DISABILITY, "A dying declaration can be the sole basis of a conviction."),
]

# (does it oppose?, argument, rebuttal). The False ones with no comment are real output
# from early runs, which the verifier passed as fully verified.
REBUTTALS = [
    (False, "The allegations fail to establish the proximate act or instigation required for abetment of suicide.",
     "Proximity between alleged harassment and suicide is required for abetment. With a month-long gap and no contact, the element of abetment is missing."),
    (False, "The petitioners lacked the mens rea to abet suicide because their conduct amounted only to harassment.",
     "Mens rea to instigate suicide must be evident; mere harassment or a snap of anger does not satisfy the intention element."),
    (False, "When the date of knowledge is pleaded and disputed, limitation cannot be decided summarily under Order VII Rule 11(d).",
     "When the date of knowledge is pleaded and disputed, limitation is a mixed question of law and fact and cannot be decided summarily."),
    (False, "On a Rule 11(d) application the court must consider only the plaint and not the defence.",
     "The defence or any pleadings in the written statement are immaterial; the decision rests solely on the plaint."),
    (True, "The allegations fail to establish the proximate act or instigation required for abetment of suicide.",
     "That ruling turned on the absence of any contact before the death. Here the accused threatened the deceased in public and the suicide note names them, so proximity is a question for trial."),
    (True, "The petitioners lacked the mens rea to abet suicide because their conduct amounted only to harassment.",
     "Conduct that leaves a person no option but suicide can amount to instigation. Repeated public threats go beyond a snap show of anger."),
    (True, "When the date of knowledge is pleaded and disputed, limitation cannot be decided summarily under Order VII Rule 11(d).",
     "A court should reject a plaint that is manifestly vexatious on a meaningful reading. A bare late date of knowledge, against a deed registered years earlier, is clever drafting to escape limitation."),
    (True, "On a Rule 11(d) application the court must consider only the plaint and not the defence.",
     "The plaint must be read with the documents filed with it. The registered sale deed annexed to this plaint itself shows that the suit is out of time."),
]
