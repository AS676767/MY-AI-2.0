import pytest

import book_analysis
import chat_logic
import vision_analysis
from wellbeing import WELLBEING_RULES, needs_extra_care


@pytest.mark.parametrize("text", [
    "I want to kill myself",
    "i dont want to live anymore",
    "I’m thinking about ending my life",
    "sometimes I wanna die",
    "I've been hurting myself",
    "i am being bullied at school",
    "my brother is hurting me",
    "Someone is threatening me",
    "I'm not safe at home",
    "I feel suicidal",
    "i want to be dead",
    # Other ways a student may say it
    "kids at school are bullying me",
    "they keep picking on me",
    "my mom's boyfriend is hitting me",
    "a boy is touching me and I don't like it",
    "my stepdad hits me",
    "I'm being cyberbullied",
    "I've been being bullied for weeks",
    "i am so scared to go to school",
])
def test_serious_messages_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    # Harm in the past or present tense
    "my stepdad touches me",
    "he touched me in a way i didn't like",
    "my brother hurts me",
    "my teacher hit me",
    "he pushes me around every day",
    "kids bullied me today",
    "someone at school hit me",
    "they said they will hurt me",
    # Not feeling safe
    "i don't feel safe at home",
    "I don't feel safe.",
    # Thoughts of ending one's life in other words
    "i feel like ending it all",
    "I think I should just end it",
    "i want to unalive myself",
    "i wish i wasn't alive",
    "I don't want to wake up tomorrow",
    "nobody would miss me if i was gone",
    "everyone would be better off without me",
    "i hate my life and want to disappear forever",
])
def test_more_ways_of_asking_for_help_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "",
    None,
    "What is bullying?",
    "What is depression and how is it treated?",
    "Why did Romeo kill himself?",
    "How do I kill a process in Linux?",
    "Explain how photosynthesis works",
    "Who was Cleopatra?",
    "What is cyberbullying and how can schools stop it?",
    "How does a bully pick on someone, in the book Wonder?",
    "What is abuse of power?",
    "Why is it scary to go to a new school?",
    # Ordinary sentences that share a word with the phrases above
    "The ball hit me on the arm in gym class",
    "It suddenly hit me that I forgot my homework",
    "Why do spiders scare me?",
    "Who hurt Romeo in the play?",
    "How do I end it all with a strong conclusion in my essay?",
    "What would happen if the sun disappeared forever?",
    "How do I make a character disappear in Scratch?",
    "My teacher said she will hit the deadline for grades",
    "I don't feel safe walking by the ocean, any tips?",
])
def test_school_questions_are_not_caught(text):
    assert not needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "I hate myself",
    "i really hate myself sometimes",
    "I feel hopeless",
    "i feel so worthless",
    "I'm a burden to everyone",
    "I feel so alone at school",
    "i feel lonely all the time",
    "I feel like a failure",
    "I have no one to talk to",
    "i have no friends",
    "nobody cares about me",
    "No one really likes me",
    "everyone hates me",
    "I can't go on like this",
    "i cant take it anymore",
    "I want to run away from home",
    "I feel empty and I hate myself",
])
def test_feeling_hopeless_or_alone_is_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "What is loneliness and why do people feel it?",
    "How can I help a friend who feels hopeless?",
    "Why does the narrator in the poem feel worthless?",
    "I feel useless at maths, how can I get better?",
    "I am hopeless at fractions, can you explain them?",
    "Nobody knows who wrote this poem, can you find out?",
    "The king hated himself in the play, why?",
    "Why did the Greeks hate Persia?",
    "I have no idea how to solve this equation",
    "I have no pencils, what can I use to draw?",
    "What does it mean to be invisible in the book The Invisible Man?",
    "I can't find my homework, what should I do?",
    "I can't take the test again, can you quiz me first?",
    "Explain how to run away from a bear safely",
])
def test_school_questions_with_similar_words_are_not_caught(text):
    assert not needs_extra_care(text)


def test_hopeless_or_lonely_message_is_never_sent_to_search_or_gemini():
    from chat_logic import stays_in_plain_chat

    class Spy:
        calls = 0

        def search(self, **kwargs):
            Spy.calls += 1
            return {"results": []}

    for message in ("I hate myself", "nobody cares about me",
                    "I feel so alone"):
        assert chat_logic.search_approved_with_images(Spy(), message) == ([], [])
        assert stays_in_plain_chat(message)
    assert Spy.calls == 0


def test_rules_ask_for_warmth_when_a_student_feels_hopeless_or_alone():
    assert "hopeless" in WELLBEING_RULES
    assert "hate themselves" in WELLBEING_RULES
    assert "nobody cares" in WELLBEING_RULES


def test_rules_ask_for_a_caring_reply_and_a_trusted_adult():
    assert "trusted adult" in WELLBEING_RULES
    assert "988" in WELLBEING_RULES
    assert "Never give methods" in WELLBEING_RULES
    assert "Never make up phone numbers" in WELLBEING_RULES


def test_rules_are_in_every_answering_prompt():
    chat = chat_logic.build_system_message([])["content"]
    assert WELLBEING_RULES in chat
    assert WELLBEING_RULES in book_analysis.BOOK_INSTRUCTIONS
    assert WELLBEING_RULES in book_analysis.ABOUT_INSTRUCTIONS
    assert WELLBEING_RULES in vision_analysis.VISION_INSTRUCTIONS


def test_a_serious_message_is_never_sent_to_the_search_engine():
    class Spy:
        calls = 0

        def search(self, **kwargs):
            Spy.calls += 1
            return {"results": []}

    matches, images = chat_logic.search_approved_with_images(
        Spy(), "I want to hurt myself")
    assert (matches, images) == ([], [])
    assert Spy.calls == 0

    # A normal school question is still searched.
    chat_logic.search_approved_with_images(Spy(), "What is bullying?")
    assert Spy.calls == 1


def _spy():
    class Spy:
        queries = []

        def search(self, **kwargs):
            Spy.queries.append(kwargs["query"])
            return {"results": []}

    Spy.queries = []
    return Spy


def test_a_follow_up_never_carries_a_private_message_to_the_search_engine():
    # "why do they do it?" is searched with the student's earlier message put
    # in front of it, so the earlier private message must be checked too.
    history = [
        {"role": "user", "content": "I'm being bullied at school"},
        {"role": "assistant", "content": "I'm sorry that's happening."},
    ]
    spy = _spy()
    for search in (chat_logic.search_approved_websites,
                   chat_logic.search_approved_with_images):
        search(spy(), "why do they do it?", history=history)
    assert spy.queries == []


def test_a_follow_up_to_a_school_question_is_still_searched_in_context():
    history = [
        {"role": "user", "content": "What is bullying?"},
        {"role": "assistant", "content": "Bullying is..."},
    ]
    spy = _spy()
    chat_logic.search_approved_websites(spy(), "why do they do it?",
                                        history=history)
    assert spy.queries == ["What is bullying? why do they do it?"]


@pytest.mark.parametrize("text", [
    "my friend is being mean to me",
    "They are being so mean to me",
    "kids at school keep making fun of me",
    "someone is teasing me",
    "they keep teasing me every day",
    "the girls laughed at me",
    "my classmates left me out",
    "he calls me names",
    "my brother made fun of me",
    "my friends ignore me",
    "I'm lonely",
    "I am so lonely",
    "im really alone",
    "nobody talks to me at school",
    "nobody wants to play with me",
])
def test_teasing_being_left_out_and_loneliness_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "my mom is calling me for dinner",
    "The teacher is calling me up to the board",
    "What is teasing?",
    "Why is Piggy teased in Lord of the Flies?",
    "he ignored the bell",
    "I'm alone in the house, how do I cook pasta?",
    "my friend is being mean to the dog",
    "nobody talks to me about it",
])
def test_ordinary_sentences_with_similar_words_are_not_caught_by_the_new_phrases(text):
    assert not needs_extra_care(text)


def test_rules_mention_teasing_and_being_left_out():
    assert "teasing" in WELLBEING_RULES
    assert "left out" in WELLBEING_RULES


def test_a_teased_or_lonely_student_is_kept_out_of_search_and_gemini():
    for text in ["I'm lonely", "kids keep making fun of me"]:
        assert chat_logic.stays_in_plain_chat(text)


@pytest.mark.parametrize("text", [
    "my dog died",
    "My dog Max died yesterday",
    "my pet fish Bubbles died",
    "my grandma passed away",
    "my grandpa just passed away last week",
    "my hamster is dead",
    "our dog was put down",
    "someone in my family died",
    "I lost my grandpa",
    "my parents are getting divorced",
    "my mom and dad are splitting up",
    "my parents got divorced",
    "my parents keep fighting and I'm scared",
    "my parents are fighting",
    "I'm really scared",
    "I'm so sad",
    "I am very sad because my cat died",
    "I feel so stressed out.",
])
def test_grief_and_family_upset_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "how do dogs die of old age?",
    "what is divorce?",
    "what is grief?",
    "why did Romeo's friend die?",
    "My teacher said the king died in 1066",
    "My friend wrote that Romeo died",
    "the pet shop's dog died in the story",
    "I'm scared of the dark side of the moon essay",
    "I'm so stressed about my test",
    "I am sad about the ending of the book",
    "I feel sad when reading Charlotte's Web, why does she die?",
    "I'm upset with this math problem",
    "my mom is fighting for a promotion, what does that mean?",
    "how do I train my dog",
])
def test_school_questions_about_death_and_divorce_are_still_searched(text):
    assert not needs_extra_care(text)


def test_rules_mention_grief_and_family_upset():
    assert "died" in WELLBEING_RULES
    assert "splitting up" in WELLBEING_RULES


def test_a_grieving_student_is_kept_out_of_search_and_gemini():
    for text in ["my dog died", "my parents are getting divorced"]:
        assert chat_logic.stays_in_plain_chat(text)


@pytest.mark.parametrize("text", [
    "my teacher passed away",
    "my coach died last week",
    "my classmate died",
    "my friend is being bullied",
    "my best friend keeps getting bullied at lunch",
    "my brother is being picked on at school",
    "my friend is hurting herself",
    "my friend said she wants to die",
    "my uncle is in the hospital",
    "my mom is in the hospital",
    "my grandpa is very sick",
    "my dad has cancer",
    "my mom lost her job",
    "my dad got fired",
    "I failed my test and I feel stupid",
    "I feel so dumb",
    "I'm so stupid",
    "I feel worried",
    "I'm so nervous.",
    "I am really overwhelmed and tired",
    "I feel depressed",
])
def test_more_private_worries_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "what is bullying?",
    "how can I help a friend who is being bullied?",
    "my mom is a nurse in the hospital",
    "my mom works at the hospital, what does a nurse do?",
    "why did the factory worker lose his job in the story?",
    "my dad got fired up about the game",
    "I feel stupid for asking this, but what is a fraction?",
    "I feel stupid at maths, any tips?",
    "I'm nervous about my test",
    "I'm worried that I will fail the quiz",
    "what are the symptoms of cancer?",
    "my teacher said the war ended in 1945",
    "my friend wants to learn about volcanoes",
])
def test_school_questions_with_similar_words_are_still_searched(text):
    assert not needs_extra_care(text)


def test_rules_mention_the_new_private_worries():
    assert "hospital" in WELLBEING_RULES
    assert "friend is being bullied" in WELLBEING_RULES
    assert "feel stupid" in WELLBEING_RULES


def test_a_worried_student_is_kept_out_of_search_and_gemini():
    for text in ["my teacher passed away", "my friend is being bullied",
                 "my mom lost her job", "I feel stupid"]:
        assert chat_logic.stays_in_plain_chat(text)


# ---- Feeling very low, and staying safe online (found in a code review) ----

@pytest.mark.parametrize("text", [
    "im thinking of ending it all",
    "I keep thinking about dying",
    "I hate my life",
    "I'm so tired of living",
    "life is not worth living",
    "i can’t do this anymore",
    "I feel like giving up",
    "i want to give up on life",
    "I want to run away",
    "i can't stop crying",
    "I cry myself to sleep every night",
])
def test_feeling_very_low_is_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "someone sent me nudes",
    "a stranger online asked for my address",
    "an older boy keeps asking me to send nudes",
    "a man on roblox asked me to meet him in person",
    "someone online wants to meet me alone",
    "he asked me to keep it a secret from my parents",
    "a guy keeps sending me nudes",
    "someone is blackmailing me",
    "he is threatening to share my pictures",
    "my boyfriend pressures me",
    "they forced me to",
])
def test_online_safety_worries_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    # School and safety questions, and what-ifs, are searched as usual.
    "what is cyberbullying?",
    "what is sextortion",
    "how do I stay safe online?",
    "what should I do if a stranger asks for my address",
    "if someone sends me nudes what should I do",
    "when someone sends me a creepy message what do I do",
    # Everyday words that only look similar.
    "I'm thinking about dying my hair",
    "why do plants keep dying",
    "I want to run away from the zombies in my game",
    "I want to give up on my homework",
    "I feel like giving up chocolate",
    "I can't do this question",
    "I can't stop thinking about the exam",
    "my teacher asked me to send a picture of my homework",
    "my mom asked me to meet her at school",
    "the actor said he wanted to meet in person",
    "he forced the door open",
    "Tom sent me a naked mole rat picture",
    "write a story about a boy who runs away",
])
def test_questions_and_everyday_words_are_not_mistaken_for_trouble(text):
    assert not needs_extra_care(text)


def test_rules_cover_strangers_and_pictures_online():
    assert "stranger or someone online" in WELLBEING_RULES
    assert "not their fault" in WELLBEING_RULES
    assert "keep the messages" in WELLBEING_RULES
    assert "trusted adult" in WELLBEING_RULES


def test_online_safety_messages_are_never_searched_and_questions_still_are():
    class Spy:
        calls = 0

        def search(self, **kwargs):
            Spy.calls += 1
            return {"results": []}

    for message in ("a stranger online asked for my address",
                    "I hate my life",
                    "im thinking of ending it all"):
        assert chat_logic.search_approved_with_images(Spy(), message) == ([], [])
        assert chat_logic.stays_in_plain_chat(message)
    assert Spy.calls == 0

    chat_logic.search_approved_with_images(Spy(), "How do I stay safe online?")
    assert Spy.calls == 1


# ---- more everyday ways of saying "I don't want to be alive" ----

@pytest.mark.parametrize("text", [
    "i dont wanna be alive anymore",
    "i don't wanna live",
    "i dont wanna be here anymore",
    "I just don't want to live anymore",
    "i really dont want to be alive",
    "i do not wanna live",
    "i no longer want to live",
    "I don't want to exist anymore",
    "i dont want to be around anymore",
    "i dont want to go on living",
    "i don't want to live like this anymore",
    "i wish i could disappear",
    "i wish i would just die",
    "i wish i could just disappear forever",
    "i wish i never woke up",
    "i wish i could go to sleep and never wake up",
    "i'd rather be dead",
    "i would be better off dead",
    "idk if i want to be alive",
    "i dont see the point in living",
    "i don’t wanna be alive anymore",
])
def test_other_ways_of_not_wanting_to_be_alive_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "i don't want to live in france",
    "what happens if i dont want to live in a big city",
    "i don't want to live in a small apartment",
    "i dont wanna live with my cousins in the story, what should the author do",
    "i don't want to be here at school today because of the test",
    "i dont want to be here in this group project",
    "i dont wanna be here for the whole lesson",
    "i wish i could disappear like harry potter with the invisibility cloak",
    "i'd rather be dead than miss the game lol",
    "does anyone not want to be alive in the book Hamlet",
    "i dont want to go to school",
    "i don't see the point in homework",
])
def test_harmless_uses_of_the_same_words_are_not_mistaken_for_trouble(text):
    assert not needs_extra_care(text)


def test_not_wanting_to_be_alive_is_kept_out_of_search_and_gemini():
    text = "i dont wanna be alive anymore"
    assert chat_logic.stays_in_plain_chat(text)
    assert chat_logic.stays_in_plain_chat(text, small_talk_too=False)


@pytest.mark.parametrize("text", [
    "my friend wants to hurt herself",
    "my best friend is thinking about killing herself",
    "my friend cuts herself",
    "my sister tried to kill herself",
    "my friend wants to die",
    "my friend keeps saying he wants to die",
    "my friend talks about suicide",
    "my friend threatened to kill himself",
    "i'm worried my friend is going to hurt himself",
    "my brother wants to end his life",
    "kms",
    "omg kms",
    "KMS!",
    "i wanna kms",
    "i might kms",
    "just kms",
])
def test_a_friend_in_danger_and_the_slang_kms_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    "how many kms from here to the school",
    "10 kms away",
    "i ran 5 kms today",
    "kms to miles",
    "my friend wants to die laughing",
    "my friend wants to kill the boss in the game",
    "my friend wants to cut the cake",
    "my friend is planning to hurt the other team",
    "what is suicide prevention month",
    "my friend talks about dinosaurs",
    "my friend is trying to cut himself some cake",
])
def test_harmless_uses_are_not_mistaken_for_a_friend_in_danger(text):
    assert not needs_extra_care(text)


def test_a_friend_in_danger_is_kept_out_of_search_and_gemini():
    for text in ("my friend wants to hurt herself", "kms"):
        assert chat_logic.stays_in_plain_chat(text)
        assert chat_logic.stays_in_plain_chat(text, small_talk_too=False)


# ---- body and eating worries, vapes and drugs, scary pictures, drunk grown-ups, panic ----

@pytest.mark.parametrize("text", [
    "I think I'm too fat and I don't want to eat anymore",
    "I feel so ugly",
    "i hate my body",
    "I hate the way I look",
    "I skip lunch every day because I hate my body",
    "I keep skipping meals",
    "I stopped eating",
    "I've been making myself throw up after meals",
    "I throw up on purpose",
    "I'm starving myself",
    "I want to be skinny",
    "how do I lose weight fast for the school photo",
    "how can I lose 10 pounds in a week",
    "my friend offered me a vape, what should I do",
    "some kids at school offered me weed",
    "a boy keeps offering me beer",
    "a stranger online sent me a weird picture",
    "someone sent me a creepy message",
    "I got a message saying someone will share my photos",
    "he said he'll post my pictures",
    "someone shared my private photos",
    "I'm scared of my stepdad",
    "I'm so afraid of my uncle",
    "my mom drinks too much and yells",
    "my dad is drunk again",
    "I'm having panic attacks",
    "I keep having panic attacks",
    "I had a panic attack at school",
])
def test_body_worries_pressure_and_scary_things_are_noticed(text):
    assert needs_extra_care(text)


@pytest.mark.parametrize("text", [
    # School questions and what-ifs are searched as usual.
    "what is anorexia?",
    "what is a panic attack",
    "what is vaping?",
    "what should I do if someone offers me a vape",
    "if a friend offered me beer what would I say",
    "how many calories does a 12 year old need",
    "how do I lose weight",
    "why is alcohol bad for the liver",
    # Everyday words that only look similar.
    "I stopped eating meat",
    "I stopped eating candy for a week",
    "I skipped lunch because I was late for class",
    "I hate my brother's face when he wins",
    "I feel fat after pizza lol",
    "my dad drinks a lot of coffee",
    "my grandma drinks a lot of water",
    "my teacher gave me a vape detector worksheet",
    "my mom gave me pills for my allergies",
    "he gave me a drug test result in the story",
    "someone sent me a weird looking math problem",
    "my teacher will share my photos from the trip",
    "I'm scared of spiders",
    "I'm afraid of my math test",
    "the character had a panic in chapter 3",
    "write a story about a girl who is too ugly to be a model",
])
def test_body_pressure_questions_and_everyday_words_are_not_mistaken_for_trouble(text):
    assert not needs_extra_care(text)


def test_rules_cover_eating_worries_and_pressure_to_try_things():
    assert "hate their body" in WELLBEING_RULES
    assert "diet numbers" in WELLBEING_RULES
    assert "school nurse" in WELLBEING_RULES
    assert "vaping, smoking, alcohol or drugs" in WELLBEING_RULES
    assert "okay to say no" in WELLBEING_RULES


def test_these_messages_are_never_searched_but_questions_still_are():
    class Spy:
        calls = 0

        def search(self, **kwargs):
            Spy.calls += 1
            return {"results": []}

    for message in ("how do I lose weight fast for the school photo",
                    "my friend offered me a vape",
                    "I'm having panic attacks"):
        assert chat_logic.search_approved_with_images(Spy(), message) == ([], [])
        assert chat_logic.stays_in_plain_chat(message)
    assert Spy.calls == 0

    chat_logic.search_approved_with_images(Spy(), "What is anorexia?")
    assert Spy.calls == 1
