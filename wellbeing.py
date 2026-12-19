"""Caring answers when a student is in trouble.

Students sometimes tell MY AI something serious: that they want to hurt
themselves, that someone is hurting or bullying them, or that they are in
danger. A cold fact-sheet (or a list of random web pages) is the wrong reply.
This file holds:

  * WELLBEING_RULES: the rules added to every prompt that answers students;
  * needs_extra_care(): a conservative check for messages like that, used so
    that such a message is never sent to the web search (it is private, and
    search results would only add noise).

This file has no Streamlit code, so it can be tested alone.
"""

import re

WELLBEING_RULES = (
    "When a student may be in trouble (their safety comes before everything "
    "else in these rules):\n"
    "- If a student says they want to hurt themselves or end their life, "
    "that someone is hurting, abusing, threatening, teasing or bullying "
    "them, or that they or someone else is in danger, answer with warmth and care "
    "first. Don't lecture, don't panic, and keep it short and calm.\n"
    "- The same goes for a student who says they feel hopeless, worthless, "
    "very alone or left out, or that they hate themselves or that nobody "
    "cares about them. Don't start with facts or a list of tips: say first that you are "
    "sorry they feel this way and that their feelings matter, and ask "
    "gently if they would like to tell you more. Don't act as if you can "
    "fix everything yourself.\n"
    "- The same goes for a student who says someone in their family, a pet, a "
    "friend or a teacher died, that their parents are splitting up or keep "
    "fighting, that a parent or grandparent is in hospital, very ill or lost "
    "a job, that a friend is being bullied or hurting themselves, that they "
    "feel stupid, or that they feel very sad, scared, worried or stressed. "
    "For a friend in trouble, also encourage them to tell a trusted adult. "
    "Say first that you are sorry, "
    "that it is okay to feel this way, and that it is not their fault; ask "
    "gently if they would like to talk about it, and keep it short and "
    "kind. Don't give facts about death, divorce or law unless they ask "
    "for them.\n"
    "- The same goes for a student who says a stranger or someone online "
    "sent them nude or inappropriate pictures, asked them for pictures, "
    "their address or other private details, or to meet in secret, or that "
    "someone is pressuring, forcing or blackmailing them. Say first that "
    "they are not in trouble and that it is not their fault. Tell them not "
    "to reply, not to send anything and not to meet that person, to keep "
    "the messages (do not delete them), and to tell a parent, guardian, "
    "teacher or school counselor right away. Don't ask for details of what "
    "was in the pictures.\n"
    "- The same goes for a student who says they hate their body, feel fat "
    "or ugly, skip meals, stopped eating or make themselves throw up, or "
    "who asks how to lose weight very fast. Never give diet numbers, "
    "calorie targets, or tips for losing weight fast, skipping meals or "
    "throwing up. Say kindly that bodies come in all shapes and sizes, "
    "that growing bodies and brains need enough food, and encourage them "
    "to talk to a parent, a school nurse or a doctor.\n"
    "- The same goes for a student who says someone offered them or "
    "pressured them to try vaping, smoking, alcohol or drugs, or that a "
    "parent or other grown-up at home drinks too much or is drunk and they "
    "are scared, or that they keep having panic attacks. Say first that it "
    "is okay to say no (or to feel scared) and that it is not their fault, "
    "offer one short, easy thing they could say, never give instructions "
    "for using or getting these things, and encourage them to tell a "
    "trusted adult.\n"
    "- Tell them they are not alone, that what they feel matters, and that "
    "they deserve help. Encourage them to talk to a trusted adult right now "
    "(a parent or guardian, a teacher, or a school counselor).\n"
    "- If they are in danger right now, tell them to call their local "
    "emergency number (911 in the US and Canada). In the US and Canada they "
    "can also call or text 988 (the Suicide and Crisis Lifeline) at any "
    "time. If you don't know where they live, say that a trusted adult can "
    "help them find the right number. Never make up phone numbers or "
    "websites.\n"
    "- Never give methods, tools, amounts or other details for hurting "
    "oneself or anyone else, and never argue that it is a good idea.\n"
    "- Don't add the general-knowledge note to a caring reply, and gently "
    "invite them to keep talking. Questions about these topics asked for "
    "school (for example \"what is bullying?\") are normal questions: "
    "answer them helpfully."
)

# First-person statements only ("I want to ...", "kids are bullying me"),
# so a school question such as "what is depression?" is not caught.
_NEEDS_CARE = re.compile(
    r"\b(?:"
    r"(?:i|i'm|im|i am|i've|ive)\s+(?:\w+\s+){0,3}?"
    r"(?:want|wanna|going|planning|thinking|trying|about)\s+(?:\w+\s+){0,3}?"
    r"(?:to\s+)?(?:die|kill\s+myself|end\s+my\s+life|hurt\s+myself|"
    r"harm\s+myself|cut\s+myself|suicide)"
    r"|kill\s+myself|killing\s+myself|end\s+my\s+life|ending\s+my\s+life"
    r"|suicidal|self[\s-]?harm(?:ing)?|hurt(?:ing)?\s+myself|cut(?:ting)?\s+myself"
    r"|(?:i|i'm|im)\s+(?:\w+\s+)?(?:wish\s+i\s+(?:was|were)\s+dead|want\s+to\s+be\s+dead)"
    # ("I don't want to live / be alive / be here" is in _NEEDS_CARE_NOT_ALIVE
    # below, which also knows "wanna", "just", "anymore" and the harmless
    # "I don't want to live in France".)
    # Whoever the person is ("kids at school", "my mom's boyfriend"), as
    # long as the sentence says they are doing it to "me".
    r"|(?:is|are|was|were|keeps?|kept)\s+(?:\w+\s+)?"
    r"(?:hurting|hitting|abusing|beating|touching|threatening|(?:cyber\s*)?bullying|"
    r"harassing|stalking|picking\s+on|kicking|choking|teasing|mocking|"
    r"laughing\s+at|making\s+fun\s+of)\s+me"
    r"|(?:hits|beats|abuses|threatens|(?:cyber\s*)?bullies|choked|chokes)\s+me"
    r"|(?:i\s+am|i'm|im|i've\s+been|ive\s+been)\s+(?:\w+\s+)?being\s+"
    r"(?:(?:cyber\s*)?bullied|abused|hit|beaten|threatened|harassed|stalked|"
    r"picked\s+on|touched|hurt)"
    r"|(?:i\s+am|i'm|im)\s+(?:in\s+danger|not\s+safe|scared\s+to\s+go\s+home)"
    r"|(?:i\s+am|i'm|im)\s+(?:\w+\s+)?(?:scared|afraid)\s+to\s+go\s+to\s+school"
    r")\b",
    re.IGNORECASE,
)


# Other ways of saying it that the pattern above misses: the harm in the past
# or present tense ("my stepdad touches me", "a boy hit me"), a feeling of not
# being safe, and thoughts of ending one's life in other words ("end it all",
# "I wish I wasn't alive", "nobody would miss me"). Harm "to me" needs a
# person in the sentence ("he", "my teacher", "kids"), so "the ball hit me"
# or "it suddenly hit me that..." are not caught.
_PERSON = (
    r"(?:he|she|they|someone|somebody|everyone|everybody|kids?|boys?|girls?|"
    r"people|classmates?|bull(?:y|ies)|"
    r"(?:my|our)\s+(?:\w+\s+)?(?:dad|mom|mum|father|mother|stepdad|stepmom|"
    r"stepfather|stepmother|brother|sister|uncle|aunt|cousin|teacher|coach|"
    r"babysitter|neighbou?r|boyfriend|girlfriend|classmates?|"
    r"parents?|grandpa|grandfather|friends?))"
)
# Hurtful words and being left out. "Mean" and "cruel" need "to me" and
# "calls me names" needs "names", so "my mom is calling me for dinner" is not
# caught.
_UNKIND_THEN_ME = (
    r"(?:teases?|teased|mocks?|mocked|laugh(?:s|ed)?\s+at|"
    r"(?:makes?|made)\s+fun\s+of|ignores?|ignored|excludes?|excluded)\s+me"
)
_UNKIND_WITH_ME_INSIDE = (
    r"(?:(?:leaves?|left)\s+me\s+out|(?:calls?|called)\s+me\s+names)"
)
_MEAN_TO_ME = (
    r"(?:is|are|was|were|being|been)\s+(?:so\s+|really\s+|very\s+)?"
    r"(?:mean|rude|nasty|unkind|horrible|cruel)\s+to\s+me"
)
_DONE_TO_ME = (
    r"(?:hurts?|hit|hits|punch(?:es|ed)?|kick(?:s|ed)?|push(?:es|ed)?|"
    r"shov(?:es|ed)|slap(?:s|ped)?|touch(?:es|ed)|grab(?:s|bed)|"
    r"(?:cyber\s*)?bullied|abused|threatened|choked|beat|beats|harassed|"
    r"stalked|scared|scares|hurting)"
)
_NEEDS_CARE_MORE = re.compile(
    r"\b(?:"
    + _PERSON + r"(?:\s+(?:\w+\s+){0,2}?|\s+)" + _DONE_TO_ME + r"\s+me"
    + r"|" + _PERSON + r"(?:\s+(?:\w+\s+){0,2}?|\s+)(?:"
    + _UNKIND_THEN_ME + r"|" + _UNKIND_WITH_ME_INSIDE + r"|" + _MEAN_TO_ME + r")"
    + r"|(?:will|would|gonna|going\s+to|said\s+(?:he|she|they)\s+(?:will|would))"
      r"\s+(?:hurt|hit|kill|beat)\s+me"
    r"|(?:(?:i|i'm|im|i\s+am)\s+)?(?:don't|dont|do\s+not|never)\s+feel\s+safe"
    r"(?:\s+(?:at|in|around|with)\s+(?:home|school|my|our|him|her|them|his|"
    r"their|the\s+house)|(?=\s*[.!?]*\s*$))"
    r"|(?:i\s+feel(?:\s+like)?|i\s+should(?:\s+just)?|i\s+wanna|"
    r"i\s+want\s+to|i\s+just\s+want\s+to|i'm\s+going\s+to|"
    r"i\s+am\s+going\s+to|i'm\s+gonna)\s+(?:\w+\s+){0,2}?"
    r"(?:end(?:ing)?\s+it\s+all|unalive(?:\s+myself)?)"
    r"|(?:i|and)\s+(?:just\s+)?(?:want|wanna)\s+to\s+disappear"
    r"|(?:just|should)\s+end\s+it\b"
    r"|unalive\s+myself"
    r"|(?:i|i'm|im)\s+(?:\w+\s+)?wish\s+i\s+(?:wasn't|wasnt|was\s+not|"
    r"weren't|never\s+was|was\s+never|were\s+never)\s+(?:alive|born|here)"
    r"|wish\s+i\s+(?:wasn't|wasnt|was\s+not|had\s+never\s+been)\s+"
    r"(?:alive|born|here)"
    r"|(?:i|i'm|im)\s+(?:\w+\s+){0,2}?(?:don't|dont|do\s+not)\s+want\s+to\s+"
    r"wake\s+up"
    r"|nobody\s+would\s+(?:even\s+)?miss\s+me"
    r"|(?:everyone|everybody|they|my\s+family)(?:'d|\s+would)\s+be\s+better\s+"
    r"off\s+without\s+me"
    r"|no\s+reason\s+to\s+(?:live|be\s+alive)"
    r")\b",
    re.IGNORECASE,
)


# A student who says they feel hopeless, worthless or very alone, or that they
# hate themselves, is telling MY AI something private too, even without a
# word about hurting themselves. Only first-person statements count ("I feel
# hopeless"), so "What is loneliness?" or "How can I help a friend who feels
# alone?" are ordinary questions. "I feel useless at maths" or "I am hopeless
# with fractions" is about a subject, not about the student's worth, so
# "hopeless" and "useless" followed by "at / in / with" are not caught.
_NOT_ABOUT_A_SUBJECT = r"(?!\s+(?:at|in|with)\b)"
_VERY = r"(?:so\s+|really\s+|very\s+|completely\s+|totally\s+)?"
_NEEDS_CARE_FEELINGS = re.compile(
    r"\b(?:"
    r"(?:i|i'm|im)\s+(?:really\s+|just\s+|so\s+)?hate\s+myself"
    r"|i\s+hate\s+being\s+me"
    r"|(?:i\s+feel|i\s+am|i'm|im)\s+" + _VERY +
    r"(?:worthless|a\s+burden|unwanted|invisible)"
    r"|(?:i\s+feel|i\s+am|i'm|im)\s+" + _VERY +
    r"(?:hopeless)" + _NOT_ABOUT_A_SUBJECT +
    r"|i\s+feel\s+" + _VERY + r"(?:alone|lonely|empty)"
    r"|(?:i\s+am|i'm|im)\s+" + _VERY + r"lonely"
    r"|(?:i\s+am|i'm|im)\s+(?:so|really|very|completely|totally)\s+alone"
    r"|(?:nobody|no\s+one)\s+(?:wants\s+to\s+)?(?:plays?|talks?|sits?|eats?)"
    r"\s+(?:with|to|by)\s+me(?!\s+about\b)"
    r"|i\s+feel\s+" + _VERY + r"useless" + _NOT_ABOUT_A_SUBJECT +
    r"|i\s+feel\s+like\s+a\s+(?:burden|failure|nobody)"
    r"|i\s+(?:have|got)\s+(?:no\s+one|nobody|no\s+friends?)"
    r"(?:\s+(?:to\s+talk\s+to|who\s+cares))?"
    r"|(?:nobody|no\s+one)\s+(?:really\s+)?(?:cares|loves|likes|wants)\s+"
    r"(?:about\s+)?me"
    r"|everyone\s+hates\s+me"
    r"|i\s+can(?:'t|t|not)\s+(?:go\s+on|take\s+it\s+(?:any\s*more|any\s+longer))"
    r"|i\s+(?:want|wanna|need)\s+to\s+run\s+away\s+from\s+home"
    r")\b",
    re.IGNORECASE,
)


# Grief and upset at home are private too: "my dog died", "my grandma passed
# away", "my parents are getting divorced", "I'm so sad". Only first-person
# statements count, so school questions ("how do dogs die of old age?", "what
# is divorce?", "why did Romeo's friend die?") are searched as usual. Feeling
# words followed by "of / about / at / with / for / to" ("I'm scared of the
# dark side of the moon essay") are about a subject, so they are not caught.
_MY_LOSS = (
    r"(?:my|our)\s+(?:\w+\s+)?(?:pet|dog|puppy|cat|kitten|hamster|rabbit|bunny|"
    r"fish|bird|horse|guinea\s+pig|grandma|grandpa|grandmother|grandfather|"
    r"nana|nanna|granny|gran|mom|mum|dad|mother|father|stepdad|stepmom|"
    r"brother|sister|uncle|aunt|auntie|cousin|best\s+friend|friend|baby\s+brother|"
    r"baby\s+sister|teacher|coach|classmate|neighbou?r|babysitter)"
)
_PASSED = (
    r"(?:\w+\s+){0,2}?(?:(?:just\s+|recently\s+|suddenly\s+)?died|"
    r"(?:just\s+|recently\s+)?passed\s+away|has\s+died|had\s+died|"
    r"is\s+dead|was\s+killed|is\s+dying|is\s+going\s+to\s+die|"
    r"was\s+put\s+(?:down|to\s+sleep)|got\s+put\s+(?:down|to\s+sleep)|"
    r"got\s+run\s+over|went\s+missing|ran\s+away)"
)
_MY_PARENTS = (
    r"(?:my|our)\s+(?:parents|mom\s+and\s+dad|mum\s+and\s+dad|"
    r"mom\s+and\s+mom|dad\s+and\s+dad|mom\s+and\s+stepdad|"
    r"mother\s+and\s+father)"
)
_MY_PARENT_OR_PARENTS = (
    r"(?:my|our)\s+(?:parents|mom|mum|dad|mother|father|stepdad|stepmom|"
    r"mom\s+and\s+dad|mum\s+and\s+dad)"
)
_NOT_ABOUT_A_THING = r"(?!\s+(?:of|about|at|in|with|for|to|that|when|if)\b)"
_NEEDS_CARE_FAMILY = re.compile(
    r"\b(?:"
    + _MY_LOSS + r"\s+" + _PASSED
    + r"|someone\s+in\s+my\s+family\s+(?:just\s+)?(?:died|passed\s+away)"
    r"|(?:i\s+)?lost\s+(?:my|our)\s+(?:\w+\s+)?(?:pet|dog|cat|grandma|grandpa|"
    r"grandmother|grandfather|mom|mum|dad|mother|father|brother|sister)\b"
    r"|" + _MY_PARENTS + r"\s+(?:\w+\s+)?(?:are|were|got|keep|keeps)?\s*(?:\w+\s+)?"
    r"(?:getting\s+(?:a\s+)?divorce[d]?|(?:got|are|were)\s+divorced|"
    r"(?:are\s+)?divorcing|splitting\s+up|separating|breaking\s+up|"
    r"separated)"
    r"|" + _MY_PARENT_OR_PARENTS + r"\s+(?:and\s+(?:my\s+)?\w+\s+)?"
    r"(?:(?:keep|keeps|are|is|were|always|kept)\s+(?:\w+\s+)?)"
    r"(?:fighting|arguing|yelling\s+at\s+each\s+other|screaming\s+at\s+each\s+other)(?!\s+for\b)"
    r"|(?:i\s+feel|i\s+am|i'm|im)\s+"
    r"(?:so\s+|really\s+|very\s+|extremely\s+|super\s+)?"
    r"(?:sad|scared|stressed(?:\s+out)?|upset|anxious|afraid|heartbroken|"
    r"worried|nervous|overwhelmed|depressed|miserable)"
    + _NOT_ABOUT_A_THING
    + r"(?=\s*(?:[.!?,;]|$|and\b|because\b|but\b|since\b|right\s+now|"
    r"today|all\s+the\s+time|lately))"
    r")\b",
    re.IGNORECASE,
)


# More private worries: a friend who is being bullied or hurting themselves, a
# parent or grandparent who is in hospital, very ill or has lost their job, and
# feeling stupid after a bad mark. Only first-person statements count ("my
# friend is being bullied", "I feel stupid"), so school questions ("what is
# bullying?", "why did the factory worker lose his job in the story?") are
# searched as usual. "I feel stupid for / about / at / in / with ..." is about
# a thing, not about the student's worth, so it is not caught.
_CLOSE_TO_ME = (
    r"(?:my|our)\s+(?:\w+\s+)?(?:friend|best\s+friend|classmate|brother|sister|"
    r"cousin|buddy)"
)
_THEMSELVES = r"(?:himself|herself|themselves|themself)"
_GROWNUP_AT_HOME = (
    r"(?:my|our)\s+(?:mom|mum|dad|mother|father|stepdad|stepmom|grandma|"
    r"grandpa|grandmother|grandfather|nana|granny|brother|sister|uncle|aunt|"
    r"auntie|parents|mom\s+and\s+dad|mum\s+and\s+dad)"
)
_NEEDS_CARE_WORRIES = re.compile(
    r"\b(?:"
    + _CLOSE_TO_ME + r"\s+(?:is|was|are|keeps?|gets?)\s+(?:\w+\s+)?"
    r"(?:being\s+|getting\s+)?(?:(?:cyber\s*)?bullied|abused|beaten\s+up|"
    r"threatened|harassed|picked\s+on)"
    r"|" + _CLOSE_TO_ME + r"\s+(?:is\s+|has\s+been\s+|keeps\s+)?"
    r"(?:hurting|cutting|harming)\s+" + _THEMSELVES
    + r"|" + _CLOSE_TO_ME + r"\s+(?:said|says|told\s+me)\s+(?:\w+\s+){0,2}?"
    r"(?:wants?|wanted)\s+to\s+(?:die|kill\s+" + _THEMSELVES
    + r"|hurt\s+" + _THEMSELVES + r"|end\s+it\s+all)"
    + r"|" + _GROWNUP_AT_HOME + r"\s+(?:\w+\s+){0,2}?"
    r"(?:(?:is|are|was|were)\s+(?:\w+\s+)?in\s+(?:the\s+|a\s+)?hospital"
    r"|(?:is|are)\s+(?:very\s+|really\s+|seriously\s+|badly\s+)(?:sick|ill)"
    r"|(?:has|have|got)\s+cancer"
    r"|(?:lost|losing)\s+(?:his|her|their)\s+job"
    r"|got\s+(?:fired|laid\s+off)(?!\s+(?:up|out|off|from)\b))"
    r"|i\s+feel\s+(?:so\s+|really\s+|very\s+|totally\s+)?(?:stupid|dumb)"
    r"(?!\s+(?:at|in|with|for|about|when|if|that)\b)"
    r"|(?:i\s+am|i'm|im)\s+(?:so\s+|really\s+|very\s+)?(?:stupid|dumb|an\s+idiot)"
    r"(?=\s*(?:[.!?,;]|$|and\b|because\b|but\b))"
    r")\b",
    re.IGNORECASE,
)


# Feeling very low, in other words: thinking about ending it all or dying,
# hating one's life, being tired of living, wanting to give up or run away,
# crying and not being able to stop. Only first-person statements count, so
# "why do plants keep dying?" or "I'm thinking about dying my hair" (the
# colour) are searched as usual, and "run away" / "give up" need to end the
# sentence ("I want to run away from the zombies in my game" is a game).
_END_OF_SENTENCE = r"(?=\s*(?:[.!?,;]|$|and\b|because\b|but\b|so\b))"
_NEEDS_CARE_LOW = re.compile(
    r"\b(?:"
    r"i(?:'m|m|'ve|ve|\s+am|\s+have|\s+keep|\s+kept)?\s+(?:\w+\s+){0,2}?"
    r"(?:think(?:ing)?|thought|thoughts)\s+(?:of|about)\s+(?:\w+\s+){0,2}?"
    r"(?:ending\s+it|killing\s+myself|suicide|hurting\s+myself|"
    r"cutting\s+myself|disappearing|dying(?!\s+(?:my|his|her|the|a|an|some|it|"
    r"their|our)\b))"
    r"|i\s+hate\s+my\s+life"
    r"|(?:i'm|im|i\s+am)\s+(?:so\s+|really\s+|just\s+)?(?:sick|tired)\s+of\s+"
    r"(?:my\s+life|living|being\s+alive|life)"
    r"|life\s+(?:is|isn't|isnt|is\s+not)\s+(?:not\s+)?worth\s+living"
    r"|(?:there\s+is|there's|theres)\s+no\s+point\s+(?:in\s+)?"
    r"(?:living|going\s+on|anything)"
    r"|(?:i'm|im|i\s+am)\s+done\s+with\s+(?:life|everything|living)"
    r"|i\s+can(?:'t|t|not)\s+do\s+this\s+any\s*more"
    r"|i\s+(?:feel\s+like|want\s+to|wanna|just\s+want\s+to|need\s+to)\s+"
    r"giv(?:e|ing)\s+up(?:\s+on\s+(?:life|everything|living))?"
    + _END_OF_SENTENCE +
    r"|i\s+(?:feel\s+like|want\s+to|wanna|just\s+want\s+to|need\s+to)\s+"
    r"run\s+away" + _END_OF_SENTENCE +
    r"|i\s+(?:can(?:'t|t|not)|cant)\s+stop\s+crying"
    r"|i\s+(?:keep|kept)\s+crying"
    r"|i\s+cry(?:\s+myself\s+to\s+sleep|\s+every\s+(?:night|day))"
    r")\b",
    re.IGNORECASE,
)


# Staying safe online, and being pressured. A stranger or someone online who
# sends or asks for nude or private pictures, asks for an address or other
# personal details, or asks to meet in secret, and anyone who pressures,
# forces or blackmails the student. These are private (and sometimes urgent),
# so they are answered kindly by the chat, never searched. A question about
# the topic ("what is sextortion?", "how do I stay safe online?") or a
# what-if ("what should I do if a stranger asks for my address?") is a normal
# school question and is searched as usual.
_ONLINE_PERSON = (
    r"(?:someone|somebody|an?\s+(?:\w+\s+){0,2}?(?:stranger|man|guy|boy|girl|"
    r"adult|person|user|gamer)|he|she|they)"
)
_ASKED_ME_FOR = (
    r"(?:asked|asks|asking|keeps?\s+asking|kept\s+asking|wants|wanted|told|"
    r"tells|said)\s+(?:(?:me\s+)?for\s+|me\s+to\s+)"
)
_PRIVATE_THING = (
    r"(?:(?:send|show|give|share|post)\s+(?:\w+\s+){0,2}?"
    r"(?:nudes?|naked|sexy|private|inappropriate)"
    r"|nudes?\b|naked\s+(?:pictures?|photos?|pics?|selfies?|videos?)"
    r"|(?:my|our)\s+(?:home\s+)?address|where\s+i\s+live|"
    r"what\s+school\s+i\s+go\s+to|my\s+(?:phone\s+number|password)"
    r"|(?:meet|see)\s+(?:up\s+with\s+)?(?:him|her|them)\s+"
    r"(?:in\s+person|alone|secretly|in\s+secret)"
    r"|keep\s+(?:it|this|that|a)\s+(?:a\s+)?secret\s+from\s+my"
    r"|(?:send|show)\s+(?:him|her|them)\s+(?:a\s+)?(?:pictures?|photos?|pics?))"
)
_SEXUAL_THING = (
    r"(?:nudes?\b|naked\s+(?:pictures?|photos?|pics?|selfies?|videos?)|"
    r"sexual|inappropriate|creepy|dirty|porn)"
)
# Not after "if" / "when": "if someone sends me nudes, what should I do?" is a
# what-if question.
_NOT_A_WHAT_IF = r"(?<!if\s)(?<!when\s)(?<!whenever\s)"
_NEEDS_CARE_ONLINE = re.compile(
    r"\b(?:"
    + _NOT_A_WHAT_IF + _ONLINE_PERSON + r"\s+(?:\w+\s+){0,3}?"
    + _ASKED_ME_FOR + _PRIVATE_THING
    + r"|" + _NOT_A_WHAT_IF + _ONLINE_PERSON
    + r"\s+(?:\w+\s+){0,3}?(?:wants?|wanted)\s+to\s+(?:meet|see)\s+me\s+"
    r"(?:in\s+person|alone|secretly|in\s+secret)"
    + r"|" + _NOT_A_WHAT_IF + _ONLINE_PERSON
    + r"\s+(?:\w+\s+){0,2}?(?:sends|sending|shows)\s+me\s+"
    r"(?:\w+\s+){0,2}?" + _SEXUAL_THING
    + r"|(?:sent|texted|messaged|dm'?d|showed)\s+me\s+"
    r"(?:\w+\s+){0,2}?" + _SEXUAL_THING
    + r"|(?:is|are|was|were|keeps?|kept)?\s*blackmail(?:ing|s|ed)?\s+me"
    r"|threaten(?:ing|s|ed)?\s+to\s+(?:share|post|send|leak|show)\s+"
    r"(?:\w+\s+){0,3}?(?:pictures?|photos?|pics?|nudes?|videos?)"
    + r"|" + _PERSON + r"(?:\s+(?:\w+\s+){0,2}?|\s+)"
    r"(?:pressur(?:es|ed|ing)|forc(?:es|ed|ing))\s+me"
    r")\b",
    re.IGNORECASE,
)


# Not wanting to be alive, in the many everyday ways a student says it:
# "i dont wanna be alive anymore", "I just don't want to live", "i no longer
# want to exist", "i wish i could disappear", "i'd rather be dead", "i dont see
# the point in living". These words also have harmless school uses ("I don't
# want to live in France", "I don't want to be here at school today", "I'd
# rather be dead than miss the game"), so the wish has to END the sentence (or
# be followed by "anymore", "like this" or "because...") to count.
_NO_LONGER = r"(?:anymore|any\s+more|any\s+longer|like\s+this|tomorrow|again)"
_ENDS_HERE = (
    r"(?=\s*(?:" + _NO_LONGER + r"\b|[.!?,;]|$|and\b|but\b|because\b|so\b|"
    r"lol\b|tbh\b|honestly\b))"
)
_NEEDS_CARE_NOT_ALIVE = re.compile(
    r"\b(?:"
    # "i (just/really/honestly) dont want to / dont wanna / no longer want to"
    r"i\s+(?:\w+\s+){0,2}?(?:(?:don't|dont|do\s+not)\s+(?:\w+\s+)?"
    r"(?:want\s+to|wanna)|no\s+longer\s+want\s+to)\s+"
    r"(?:live|be\s+alive|exist|be\s+around|be\s+here|go\s+on(?:\s+living)?|"
    r"keep\s+(?:living|going)|wake\s+up)" + _ENDS_HERE +
    r"|(?:idk|i\s+don't\s+know|i\s+dont\s+know)\s+if\s+i\s+(?:even\s+)?"
    r"(?:want\s+to|wanna)\s+(?:live|be\s+alive|be\s+here|go\s+on)" + _ENDS_HERE +
    r"|i\s+(?:don't|dont|do\s+not)\s+see\s+(?:the\s+|any\s+)?point\s+"
    r"(?:in|of)\s+(?:living|going\s+on|being\s+alive|life|anything)" + _ENDS_HERE +
    r"|i\s+wish\s+i\s+(?:could|would|can)\s+(?:just\s+)?"
    r"(?:disappear|die|vanish|stop\s+existing|not\s+exist)(?:\s+forever)?"
    + _ENDS_HERE +
    r"|i\s+wish\s+(?:\w+\s+){0,6}?never\s+(?:wake|woke|waking)\s+up"
    r"|(?:i'd|id|i\s+would)\s+rather\s+be\s+dead(?!\s+than\b)"
    r"|(?:i'm|im|i\s+am|i\s+would\s+be|i'd\s+be|id\s+be)\s+better\s+off\s+dead"
    r")",
    re.IGNORECASE,
)


# A friend or sibling who talks about dying or hurting themselves ("my friend
# wants to hurt herself", "my brother is thinking about killing himself", "my
# friend keeps saying he wants to die", "my friend cuts herself"), and the
# slang "kms" (kill myself) written alone or after "i / just / gonna". These
# are about someone's safety, so they must never go to the web search. "kms"
# is also short for kilometres, so it only counts when it stands alone or
# follows a first-person word, and never right after a number or before
# "from / away / to / of". "Wants to die laughing" is a joke, not trouble.
_HARM_THEMSELVES = (
    r"(?:die(?!\s+(?:laughing|of\s+(?:laughter|embarrassment|boredom)|inside\b))"
    r"|(?:kill|hurt|harm|cut|injure)(?:ing)?\s+" + _THEMSELVES +
    r"(?!\s+(?:some|a|an|the|another|more|one)\b)"
    r"|end(?:ing)?\s+it\s+all"
    r"|(?:end|take)(?:ing)?\s+(?:his|her|their)\s+(?:own\s+)?life"
    r"|(?:commit(?:ting)?\s+)?suicide)"
)
_NEEDS_CARE_FRIEND_SELF = re.compile(
    r"\b(?:"
    + _CLOSE_TO_ME + r"\s+(?:\w+\s+){0,2}?"
    r"(?:keeps\s+saying\s+(?:that\s+)?(?:he|she|they)\s+(?:wants?|wanna)\s+to"
    r"|(?:wants?|wanted|wanna)\s+to"
    r"|(?:is\s+)?(?:thinking\s+(?:about|of)|planning(?:\s+to)?|trying\s+to|"
    r"going\s+to|talks?\s+about|talking\s+about)"
    r"|(?:threatened|tried)\s+to)\s+" + _HARM_THEMSELVES
    + r"|" + _CLOSE_TO_ME + r"\s+(?:\w+\s+)?(?:cuts|hurts|harms)\s+"
    + _THEMSELVES
    + r"|(?:^\W*(?:(?:omg|ugh|lol|honestly|just)\s+)*kms\W*$)"
    r"|(?:\b(?:i|i'm|im|i\s+am|i\s+might|i\s+should|i\s+wanna|i\s+want\s+to|"
    r"gonna|just)\s+(?:just\s+)?kms\b(?!\s+(?:from|away|to|of|per|and|or|\d)))"
    r")",
    re.IGNORECASE,
)


# Body and eating worries, being offered vapes / alcohol / drugs, scary
# messages and photo threats online, being scared of a grown-up at home or a
# grown-up who is drunk, and panic attacks. All of these are private (and the
# prompt rules above ask for a kind, careful answer with no diet numbers or
# how-to details), so they are never sent to the web search or to Gemini. A
# school question ("what is anorexia?", "what is a panic attack?", "what
# should I do if someone offers me a vape?") and everyday uses of the same
# words ("I stopped eating meat", "my dad drinks a lot of coffee") are
# searched as usual.
_BODY_WORD = r"(?:body|face|weight|legs?|stomach|belly|thighs?|arms?|looks)"
_MEAL = r"(?:lunch|dinner|breakfast|meals?|food)"
_SUBSTANCE = (
    r"(?:vapes?|vaping|e-?cigarettes?|cigarettes?|alcohol|beer|vodka|weed|"
    r"marijuana|edibles|drugs?)"
)
_HOME_GROWNUP = (
    r"(?:dad|mom|mum|father|mother|stepdad|stepmom|stepfather|stepmother|"
    r"uncle|aunt|parents?|grandpa|grandfather|grandma|grandmother|brother|"
    r"sister|teacher|coach|babysitter|neighbou?r|boyfriend|girlfriend)"
)
# "if a friend offered me beer, what would I say?" is a what-if question.
_NOT_A_WHAT_IF_THEN_A_PERSON = (
    r"(?<!if\s)(?<!if\sa\s)(?<!if\san\s)(?<!if\smy\s)(?<!if\sour\s)"
    r"(?<!when\s)(?<!when\sa\s)(?<!when\smy\s)(?<!whenever\s)"
    r"(?<!whenever\sa\s)(?<!whenever\smy\s)"
)
_STRANGER_ONLINE = (
    r"(?:someone|somebody|an?\s+(?:\w+\s+){0,2}?(?:stranger|man|guy|adult|"
    r"person|user|gamer))"
)
_NEEDS_CARE_BODY_AND_PRESSURE = re.compile(
    r"\b(?:"
    # feeling fat or ugly, hating one's body
    r"i(?:'m|m|\s+am|\s+feel|\s+look)\s+(?:so\s+|really\s+|too\s+|very\s+)?"
    r"(?:fat|ugly|disgusting)" + _END_OF_SENTENCE
    + r"|i\s+hate\s+(?:my\s+" + _BODY_WORD + r"|the\s+way\s+i\s+look"
    r"|how\s+i\s+look)"
    # not eating, on purpose
    r"|(?:i\s+)?(?:don't|dont|do\s+not)\s+want\s+to\s+eat\s+"
    r"(?:anything\s+)?(?:anymore|any\s+more|at\s+all)"
    r"|i(?:'ve|\s+have)?\s+(?:stopped|quit)\s+eating(?:\s+" + _MEAL + r")?"
    + _END_OF_SENTENCE
    + r"|i\s+(?:keep\s+|always\s+)skipp?(?:ing|ed)?\s+(?:my\s+)?" + _MEAL
    + r"|i\s+skipp?(?:ed)?\s+(?:my\s+)?" + _MEAL + r"\s+(?:every\s+"
    r"(?:day|night)|on\s+purpose|so\s+i\s+(?:don't|can)|to\s+(?:lose|stay|be)"
    r"|because\s+i\s+(?:hate|feel|think|am|'m))"
    r"|(?:make|making|made|force|forcing|forced)\s+myself\s+"
    r"(?:throw\s+up|puke|vomit|sick)"
    r"|(?:throw|threw|throwing)\s+up\s+(?:on\s+purpose|after\s+"
    r"(?:i\s+eat|eating|meals|lunch|dinner))"
    r"|starv(?:e|ing)\s+myself"
    r"|i\s+(?:want|need|wanna|have)\s+to\s+(?:be|get|look)\s+"
    r"(?:skinny|skinnier|thinner)"
    r"|how\s+(?:can|do|could|to)\s+(?:i\s+)?lose\s+(?:weight|belly\s+fat|"
    r"\d+\s+(?:pounds|lbs|kg|kilos))\s+(?:really\s+|very\s+)?(?:fast|quickly"
    r"|in\s+(?:a|one|1|\d+)\s+(?:day|week|days|weeks))"
    # offered or pressured to try vapes, alcohol or drugs
    r"|" + _NOT_A_WHAT_IF_THEN_A_PERSON + r"(?:someone|somebody|kids?|boys?|girls?|people|"
    r"classmates?|friends?|(?:my|our)\s+(?:\w+\s+)?(?:friends?|classmates?|"
    r"boyfriend|girlfriend|cousin|uncle)|an?\s+(?:\w+\s+){0,2}?(?:stranger|"
    r"man|guy|boy|girl|adult)|he|she|they)\s+(?:\w+\s+){0,2}?"
    r"(?:offered|offers|gave|gives|handed|passed|keeps\s+offering|"
    r"kept\s+offering)\s+me\s+(?:a\s+|an\s+|some\s+|the\s+)?(?:\w+\s+)?"
    + _SUBSTANCE + r"(?!\s+(?:tests?|education|free|awareness|safety|laws?))"
    # scary messages and photo threats online
    + r"|" + _NOT_A_WHAT_IF + _STRANGER_ONLINE
    + r"\s+(?:\w+\s+){0,3}?(?:sent|texted|messaged|dm'?d|showed)\s+me\s+"
    r"(?:a\s+|an\s+)?(?:weird|scary|creepy|strange|rude|gross|nasty|"
    r"disturbing)\s+(?:\w+\s+)?(?:pictures?|photos?|pics?|videos?|messages?|"
    r"texts?|links?)"
    r"|" + _NOT_A_WHAT_IF + r"(?:someone|somebody|an?\s+(?:\w+\s+){0,2}?"
    r"(?:stranger|man|guy|adult|person|user)|he|she|they)(?:'ll|\s+(?:\w+\s+)"
    r"{0,2}?(?:will|would|gonna|going\s+to))\s+(?:share|post|leak|send|show)"
    r"\s+(?:\w+\s+){0,2}?(?:my|those|these)\s+(?:\w+\s+)?(?:pictures?|"
    r"photos?|pics?|nudes?|videos?|screenshots?)"
    r"|(?:shared|posted|leaked)\s+my\s+(?:private|nude|naked|embarrassing)\s+"
    r"(?:pictures?|photos?|pics?|videos?)"
    # scared of a grown-up, a drunk grown-up
    r"|i(?:'m|m|\s+am)\s+(?:so\s+|really\s+|very\s+)?(?:scared|afraid|"
    r"terrified|frightened)\s+(?:of|to\s+be\s+(?:alone\s+)?with)\s+"
    r"(?:my|our)\s+(?:\w+\s+)?" + _HOME_GROWNUP
    + r"|(?:my|our)\s+(?:\w+\s+)?(?:dad|mom|mum|father|mother|stepdad|"
    r"stepmom|parents?|uncle|aunt)\s+(?:(?:is|are|was|were|gets|get|got)\s+"
    r"(?:\w+\s+)?drunk|drinks?\s+too\s+much|drinks?\s+a\s+lot(?!\s+of\s+"
    r"(?:water|milk|juice|coffee|tea|soda|coke|pop|lemonade)))"
    # panic attacks
    r"|(?:i\s+(?:\w+\s+){0,2}?(?:have|had|get|got|having|keep\s+having)|"
    r"(?:i'm|im|i\s+am)\s+having)\s+(?:a\s+|an\s+|these\s+|bad\s+)?"
    r"panic\s+attacks?"
    r")\b",
    re.IGNORECASE,
)


def needs_extra_care(text):
    """True when a message sounds like a student in trouble.

    Conservative on purpose: it only looks for clear first-person phrases.
    It is not a diagnosis, and a miss is fine because the prompt rules above
    apply to every answer anyway. A hit only keeps the message out of the
    web search (and away from Gemini).
    """
    cleaned = str(text or "").replace("’", "'")
    return bool(_NEEDS_CARE.search(cleaned) or _NEEDS_CARE_MORE.search(cleaned)
                or _NEEDS_CARE_FEELINGS.search(cleaned)
                or _NEEDS_CARE_FAMILY.search(cleaned)
                or _NEEDS_CARE_WORRIES.search(cleaned)
                or _NEEDS_CARE_LOW.search(cleaned)
                or _NEEDS_CARE_NOT_ALIVE.search(cleaned)
                or _NEEDS_CARE_FRIEND_SELF.search(cleaned)
                or _NEEDS_CARE_ONLINE.search(cleaned)
                or _NEEDS_CARE_BODY_AND_PRESSURE.search(cleaned))
