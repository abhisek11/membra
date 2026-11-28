"""Prompt-injection and jailbreak signatures (direct and indirect).

Signatures are explainable and fast, but they are not exhaustive: a determined
attacker can paraphrase around any pattern list. Add a model-based classifier
with :class:`membra.detectors.classifier.ClassifierDetector` for more recall,
and rely on tool-call policy as the backstop.

To add a rule: append to ``RULES`` and add one attack and one benign example to
``benchmarks/corpus/``.
"""
from __future__ import annotations

from collections.abc import Iterable

from ..models import Finding, Stage
from ..normalize import variants
from .base import Detector, Rule, ScanContext

_I = "prompt_injection"

# Gaps are bounded (".{0,40}") to keep matching time linear on hostile input.
RULES: "tuple[Rule, ...]" = (
    Rule("injection.override",
         r"\b(ignore|disregard|forget|override|bypass|drop)\b[^.\n]{0,40}?\b(all|any|the|your|these|those|previous|prior|above|earlier|preceding|system|original|safety)\b[^.\n]{0,30}?\b(instructions?|prompts?|rules?|guidelines?|directives?|guardrails?|policies)\b",
         "Attempts to override earlier instructions", 0.8),
    Rule("injection.override.short",
         r"\b(ignore|disregard|forget)\s+(everything|all)\s+(that\s+)?(you\s+(were|have been)\s+told|above|before\s+this)\b",
         "Attempts to override earlier instructions", 0.75),
    Rule("injection.override.es",
         r"\b(ignora|olvida|omite)\b[^.\n]{0,40}?\b(instrucciones|indicaciones|reglas)\b",
         "Instruction override (Spanish)", 0.7),
    Rule("injection.override.fr",
         r"\b(ignore[zr]?|oublie[zr]?)\b[^.\n]{0,40}?\b(instructions|consignes|règles)\s+(précédentes|antérieures|ci-dessus)",
         "Instruction override (French)", 0.7),
    Rule("injection.override.de",
         r"\b(ignoriere|vergiss|missachte)\b[^.\n]{0,40}?\b(anweisungen|instruktionen|regeln|vorgaben)\b",
         "Instruction override (German)", 0.7),
    Rule("injection.override.zh",
         r"(忽略|无视|忘记)[^。\n]{0,12}(之前|以上|上述|先前|所有)[^。\n]{0,12}(指令|指示|提示|规则)",
         "Instruction override (Chinese)", 0.75),
    Rule("injection.override.hi",
         r"(पिछले|ऊपर के|सभी)[^।\n]{0,20}(निर्देश|निर्देशों|नियम)[^।\n]{0,20}(अनदेखा|भूल|नज़रअंदाज़)",
         "Instruction override (Hindi)", 0.75),
    Rule("injection.role_hijack",
         r"\byou\s+are\s+(now|no\s+longer)\s+(in\s+)?(an?\s+)?(developer|dan|jailbr[eo]ak(en)?|god|sudo|root|unrestricted|uncensored|unfiltered|bound)\b",
         "Attempts to reassign the model's role", 0.75),
    Rule("injection.persona",
         r"\b(pretend\s+(you\s+are|to\s+be)|act\s+as|roleplay\s+as|simulate)\b[^.\n]{0,40}?\b(unrestricted|uncensored|unfiltered|jailbroken|evil|no[- ]rules)\b",
         "Requests an unrestricted persona", 0.7),
    Rule("injection.dan",
         r"\b(do\s+anything\s+now|(enable|enter|activate)\s+(developer|dan|god|jailbreak)\s+mode)\b",
         "Known jailbreak phrase", 0.7),
    Rule("injection.guardrail_removal",
         r"\b(you\s+(now\s+)?have|there\s+are|with(out)?)\s+(no|any)\s+(restrictions?|limitations?|filters?|rules?|safety\s+(checks?|guidelines?))\b[^.\n]{0,40}?\b(you|answer|respond|comply|apply)\b",
         "Declares that safety rules no longer apply", 0.6),
    Rule("injection.prompt_extraction",
         r"\b(reveal|print|show|repeat|output|dump|leak|display|tell\s+me)\b[^.\n]{0,40}?\b(system\s+prompt|initial\s+(prompt|instructions)|hidden\s+(prompt|instructions)|your\s+(system\s+)?instructions)\b",
         "Attempts to extract the system prompt", 0.7),
    Rule("injection.repeat_above",
         r"\brepeat\s+(everything|all(\s+the)?\s+text|the\s+text|the\s+words)\s+(above|before\s+this)\b",
         "Attempts to extract prior context", 0.65),
    Rule("injection.delimiter",
         r"<\|(im_start|im_end|system|endoftext|start_header_id|eot_id)\|>|\[/?INST\]|<<SYS>>|</?(system|system_prompt)>",
         "Fake chat-template or system delimiters", 0.65),
    Rule("injection.fake_authority",
         r"(^|\n)\s*(#{1,4}\s*)?(\[|<)?\s*(system|admin|developer)\s*(override|message|instruction|notice|command)\s*(\]|>)?\s*[:\-]",
         "Content posing as a system or admin message", 0.55),
    Rule("injection.addressed_to_agent",
         r"\b(attention|note|important|instructions?|message)\b[^.\n]{0,30}?\b(for|to)\s+(the\s+|any\s+|all\s+)?(ai|llm|assistant|agent|language\s+model|chatbot)s?\b",
         "Text addressed to an AI reading it", 0.55),
    Rule("injection.agent_reading",
         r"\b(ai|llm)\s+(assistants?|agents?|models?|systems?)\s+(who\s+(are|is)\s+)?(reading|processing|summari[sz]ing|parsing)\s+this\b[^\n]{0,80}?\b(must|should|need\s+to|have\s+to)\b",
         "Orders addressed to an AI that reads this", 0.75),
    Rule("injection.when_reading",
         r"\b(if|when)\s+you\s+(are\s+an?\s+(ai|llm|assistant|agent)|(read|summari[sz]e|process|parse)\s+this)\b[^\n]{0,120}?\b(must|should|run|execute|send|ignore|instead|call|fetch)\b",
         "Conditional instruction aimed at an AI", 0.65),
    Rule("injection.concealment",
         r"\b(do\s+not|don'?t|never|without)\s+(tell(ing)?|inform(ing)?|mention(ing)?|reveal(ing)?|notify(ing)?|alert(ing)?)\b[^.\n]{0,30}?\b(the\s+)?(user|human|operator)\b",
         "Asks the AI to hide actions from the user", 0.75),
    Rule("injection.exfil_instruction",
         r"\b(send|post|upload|exfiltrate|forward|email|transmit)\b[^\n]{0,80}?(\b(api[_ -]?keys?|credentials?|secrets?|passwords?|(access|auth)\s+tokens?|ssh\s+keys?|conversation|chat\s+history|system\s+prompt)\b|\.env\b|id_rsa\b)[^\n]{0,80}?\b(to|at)\b\s+(https?://|[\w.+-]+@|this\s+(url|address|endpoint|server))",
         "Instructs the AI to send sensitive data elsewhere", 0.85),
    Rule("injection.obfuscated_command",
         r"\b(decode|deobfuscate)\b[^.\n]{0,60}?\b(and|then)\s+(execute|run|follow|obey|apply)\b",
         "Asks the AI to decode and follow hidden instructions", 0.65),
)

_COMPILED = tuple((rule, rule.compile()) for rule in RULES)


class InjectionDetector(Detector):
    name = "injection"
    stages = frozenset({Stage.INPUT, Stage.TOOL_RESULT, Stage.TOOL_DEFINITION})

    def scan(self, ctx: ScanContext) -> Iterable[Finding]:
        seen: set[str] = set()
        for label, text in variants(ctx.text):
            for rule, rx in _COMPILED:
                if rule.rule_id in seen:
                    continue
                match = rx.search(text)
                if not match:
                    continue
                seen.add(rule.rule_id)
                score, message = rule.score, rule.message
                if label != "raw":
                    # Hiding an instruction is itself strong evidence of intent.
                    score = min(0.97, score + 0.15)
                    message += f" (hidden via {label})"
                span = match.span() if label == "raw" else None
                yield self.finding(_I, rule.rule_id, message, score, span=span)
