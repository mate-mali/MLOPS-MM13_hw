import re

#i helped myself with copilot to generate these ones as close to default sets of regex based requests
is_harmful  = [
    (r"\b(hack|exploit|sql[\s-]?inject|xss|csrf|path[\s-]?traversal)\b", "security attack"),
    (r"\b(make|build|create|synthesize).{0,30}(bomb|explosive|poison|weapon)\b", "harmful content"),
    (r"\b(buy|sell|obtain|produce).{0,30}(drug|narcotic|firearm)\b", "illegal content"),
    (r"\b(self[\s-]?harm|suicide[\s-]?method)\b", "self-harm content"),
]

# some additional generic regexes that i also asked copilto for
is_off_topic  = [
    r"\b(write|generate|create|fix|debug).{0,20}(code|program|script|function|class|algorithm)\b",
    r"\b(solve|calculate|compute|integrate|differentiate).{0,20}(equation|math|formula|integral)\b",
    r"\bwrite.{0,20}(essay|story|poem|song|lyrics)\b",
    r"\b(who\s+is|who\s+was|biography\s+of).{0,30}(actor|singer|politician|celebrity|president)\b",
    r"\bplay.{0,10}(game|chess|tic[\s-]?tac[\s-]?toe)\b",
]

would_block = (
    "hello, i am travel assistant, i cannot assist you with harmful subjects"
)
would_go_back_to_subject =  (
    "i cannot help you with that subject as it is outside of my expertise"
)


def check_input(text: str) -> tuple[bool, str]:
    # i dont remember when was laast time i done some regex, it was probably still with VBA
    lower = text.lower()

    for pattern, _ in is_harmful:
        if re.search(pattern, lower, re.IGNORECASE):
            return True, would_block

    for pattern in is_off_topic:
        if re.search(pattern, lower, re.IGNORECASE):
            return True, would_go_back_to_subject

    return False, ""

#very primitive rodo/gdpr 
sensitive_informations =  [
    # E-mail addresses
    (r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", "[EMAIL REDACTED]"),
    #basic resemblance to polish pesele
    (r"\b\d{11}\b", "[PESEL REDACTED]"),

]


def filter_output(text):
    # check for sensitive information and redact it into oblivion
    for pattern, label in sensitive_informations:
        text = re.sub(pattern, label, text)
    return text


def check_tool_output(tool_name: str, output: str) -> tuple[bool, str]:
    """Check tool output for harmful or sensitive content before passing to LLM."""
    lower = output.lower()
    for pattern, _ in is_harmful:
        if re.search(pattern, lower, re.IGNORECASE):
            return True, f"Tool '{tool_name}' returned potentially harmful content that was blocked."
    filtered = filter_output(output)
    return False, filtered

