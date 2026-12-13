"""Run the local structured interview: python -m mechiq.interview_cli."""
from mechiq.interview import answer_question, next_step, update_safety
from mechiq.safety import Presence, SafetyFlag


def main() -> int:
    answers: dict[str, str] = {}
    print("MechIQ research prototype. Do not use while driving.")
    print("Enter unknown when unsure, or quit to exit. Report only prior observations.")
    print("At any prompt, report a new urgent hazard with: hazard <flag>")
    print("Hazard flags: " + ", ".join(flag.value for flag in SafetyFlag))
    while True:
        step = next_step(answers)
        if step.question is None:
            print("\n" + step.message)
            for area in step.possible_areas:
                print("- " + area)
            return 0
        question = step.question
        print("\n" + question.prompt)
        if question.options:
            print(" / ".join(question.options))
        try:
            value = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nInterview ended.")
            return 0
        if value == "quit":
            return 0
        try:
            if value.startswith("hazard "):
                answers = update_safety(answers, SafetyFlag(value.removeprefix("hazard ").strip()), Presence.PRESENT)
            else:
                answers = answer_question(answers, question.id, value)
        except (ValueError, TypeError) as error:
            print(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
