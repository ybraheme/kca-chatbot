"""
Social interaction classification for the KCA University Student Support Assistant.

Handles:
- Greetings
- Gratitude
- Goodbyes
- Identity questions
- Capability questions
- Requests for clarification
- Potentially urgent student situations

Designed to handle informal English, SMS shorthand and common typos.
"""

import re
from difflib import get_close_matches

# ============================================================
# 1. TEXT NORMALIZATION
# ============================================================

def _normalise(text: str) -> str:
    """Normalize text, expand common shorthand and remove punctuation."""

    text = text.lower().strip()

    # Normalize common contractions before removing punctuation
    contractions = {
        "i'm": "i am",
        "i've": "i have",
        "i'll": "i will",
        "don't": "do not",
        "doesn't": "does not",
        "can't": "cannot",
        "won't": "will not",
        "isn't": "is not",
        "aren't": "are not",
        "didn't": "did not",
        "wouldn't": "would not",
        "couldn't": "could not",
        "shouldn't": "should not",
        "you're": "you are",
        "you've": "you have",
        "what's": "what is",
        "that's": "that is",
        "it's": "it is",
    }

    for short, expanded in contractions.items():
        text = re.sub(
            rf"\b{re.escape(short)}\b",
            expanded,
            text
        )

    # Remove punctuation
    text = re.sub(r"[^\w\s]", " ", text)

    # Normalize whitespace
    text = re.sub(r"\s+", " ", text).strip()

    # Common SMS shorthand and informal spelling
    replacements = {
        "u": "you",
        "r": "are",
        "pls": "please",
        "plz": "please",
        "thx": "thanks",
        "thanx": "thanks",
        "wat": "what",
        "wats": "what is",
        "watsup": "what is up",
        "hv": "have",
        "dnt": "do not",
        "im": "i am",
        "msg": "message",
        "xam": "exam",
        "xams": "exams",
        "skul": "school",
        "tmrw": "tomorrow",
        "nite": "night",
        "asap": "urgent",
    }

    words = text.split()
    words = [replacements.get(word, word) for word in words]

    return " ".join(words)

# ============================================================
# 2. SOCIAL KEYWORDS
# ============================================================

GREETING = [
    "hello", "hi", "hey", "hallo", "hiya", "greetings",
    "good morning", "good afternoon", "good evening",
    "how are you", "how are you doing",
    "how you doing", "how is it going",
    "what is up", "morning", "afternoon", "evening"
]

THANKS = [
    "thank you", "thanks", "thankyou",
    "appreciate", "asante", "asante sana"
]

GOODBYE = [
    "bye", "goodbye", "see you",
    "later", "good night", "cheers", "exit", "quit"
]

IDENTITY = [
    "who are you", "what are you",
    "what is your name", "your name",
    "are you a bot", "are you a robot",
    "are you human", "what do you do",
    "how do you work", "you are a bot",
    "you are a robot"
]

CAPABILITY = [
    "what can you do", "what can i ask",
    "what do you cover", "what topics",
    "what categories", "what subjects",
    "name all", "list all",
    "what are you capable of",
    "what do you help with",
    "what can you help with",
    "what can you help me with"
]

# ============================================================
# 3. MATCHING UTILITIES
# ============================================================

def _contains_phrase(text: str, phrases: list[str]) -> bool:
    """Match complete phrases rather than accidental substrings."""

    for phrase in phrases:
        pattern = rf"(?<!\w){re.escape(phrase)}(?!\w)"

        if re.search(pattern, text):
            return True

    return False

def _is_fuzzy_greeting(text: str) -> bool:
    """Recognize common misspellings of short greeting words."""

    words = text.split()

    # Fuzzy matching only for short, single-word greetings
    if len(words) != 1:
        return False

    if len(words[0]) < 3:
        return False

    matches = get_close_matches(
        words[0],
        ["hello", "hallo", "hiya", "hey"],
        n=1,
        cutoff=0.85
    )

    return bool(matches)

# ============================================================
# 4. SOCIAL CLASSIFICATION
# ============================================================

def classify_social(question: str):
    """
    Classify simple social interactions.

    Returns:
        greeting, thanks, goodbye, identity, capability or None.
    """

    q = _normalise(question)

    if not q:
        return None

    # Prevent long academic questions from being classified as small talk
    if len(q.split()) > 10:
        return None

    # Specific questions take priority
    if _contains_phrase(q, IDENTITY):
        return "identity"

    if _contains_phrase(q, CAPABILITY):
        return "capability"

    # Greetings should be standalone, not part of academic questions
    if q in GREETING:
        return "greeting"

    # Allow greeting + simple conversational follow-up
    greeting_starts = (
        "hello ", "hi ", "hey ", "hallo ", "hiya ",
        "good morning ", "good afternoon ", "good evening "
    )

    if q.startswith(greeting_starts):
        remainder = q.split(" ", 1)[1]

        conversational = [
            "how are you",
            "how are you doing",
            "how is it going",
            "how are things",
            "hope you are well"
        ]

        if _contains_phrase(remainder, conversational):
            return "greeting"

    if _is_fuzzy_greeting(q):
        return "greeting"

    if _contains_phrase(q, THANKS):
        return "thanks"

    if q in GOODBYE:
        return "goodbye"

    return None

# ============================================================
# 5. STATIC SOCIAL RESPONSES
# ============================================================

SOCIAL_RESPONSES = {

    # The "greeting" and "capability" keys are intercepted in app.py 
    # to dynamically inject database categories.
    "greeting": (
        "Hello! 👋 I'm the KCA Student Support Assistant. "
        "How can I help you today?"
    ),

    "thanks": (
        "You're welcome! 😊 "
        "Let me know if you need any further assistance."
    ),

    "goodbye": (
        "Goodbye! Good luck with your studies. 📚"
    ),

    "identity": (
        "I'm the KCA Student Support Assistant, an automated "
        "chatbot designed to answer questions using available "
        "university documents. I'm not a human, but I'm here "
        "to help you find information. What would you like to know?"
    )
}

# ============================================================
# 6. META QUESTIONS
# ============================================================

def is_meta_question(question: str) -> bool:
    """Detect requests to clarify or simplify a previous answer."""

    q = _normalise(question)

    triggers = [
        "explain simpler",
        "explain more simply",
        "simpler",
        "do not understand",
        "not understand",
        "what does that mean",
        "rephrase",
        "in simple terms",
        "eli5",
        "can you clarify",
        "what do you mean",
        "explain that again",
        "say that again",
        "more detail",
        "tell me more",
        "i do not get it",
        "i do not understand",
        "explain again",
        "break it down",
        "make it easier to understand",
        "give me an example"
    ]

    return _contains_phrase(q, triggers)

# ============================================================
# 7. POTENTIALLY URGENT STUDENT SITUATIONS
# ============================================================

def is_emergency(question: str) -> bool:
    """
    Detect potentially urgent academic, financial or emotional
    situations requiring additional attention.

    This is a keyword-based signal, not a clinical diagnosis
    or a definitive assessment of risk.
    """

    q = _normalise(question)

    triggers = [
        # Academic distress
        "going to fail",
        "i will fail",
        "i am going to fail",
        "expelled",
        "suspended",
        "missed the deadline",
        "missed deadline",
        "exam is tomorrow",
        "exam tomorrow",
        "missed my exam",
        "missed exam",
        "missed exams",
        "missed the exam",
        "failed my exam",
        "failed exam",
        "i failed",

        # Financial distress
        "cannot afford",
        "cannot pay",
        "financial ruin",
        "unable to pay fees",
        "cannot pay fees",

        # Emotional distress
        "do not know what to do",
        "i do not know what to do",
        "urgent",
        "emergency",
        "desperate",
        "panicking",
        "i am panicking",
        "i feel hopeless",
        "i cannot cope",

        # Self-harm and suicide-related expressions
        "suicidal",
        "want to die",
        "i want to die",
        "ending it",
        "end my life",
        "kill myself",
        "hurt myself",
        "self harm",
        "self harming"
    ]

    return _contains_phrase(q, triggers)