"""Reference schemes: optional plug-ins that recognise citation formats inside questions.

The core needs none of them. Any reference stored on the shelf in square brackets
(for example "[Section 4.2]" or "[Confessions, Book I, para. 1]") is found when it appears
word for word in a question. A scheme adds smarter parsing for one kind of collection,
for example turning "1 Cor 13:4-7" into the stored ids 1Cor.13.4 ... 1Cor.13.7.

A scheme is a module with two functions:
    find(question) -> list of stored reference ids (an id ending in "." means "everything under it")
    human(ref)     -> a readable form of a stored id, or None if the id is not this scheme's
Enable schemes in librarian.json:  "reference_schemes": ["bible"]
"""
import importlib


def load(names):
    return [importlib.import_module(f"{__name__}.{n}") for n in names]


def human(schemes, ref):
    for s in schemes:
        h = s.human(ref)
        if h:
            return h
    return ref
