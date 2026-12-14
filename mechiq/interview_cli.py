"""Run the local structured interview: python -m mechiq.interview_cli."""
from mechiq.interview_session import InterviewSession
from mechiq.safety import Presence, SafetyFlag, assess_safety


def main() -> int:
    session = InterviewSession()
    print("MechIQ research prototype. Do not use while driving.")
    print("Enter unknown when unsure, or quit to exit. Report only prior observations.")
    print("At any prompt, report a new urgent hazard with: hazard <flag>")
    print("Hazard flags: " + ", ".join(flag.value for flag in SafetyFlag))
    print("Correct a previous non-safety answer with: correct <question_id> <answer>")
    print("Use answers to display recorded question identifiers and answers.")
    while True:
        step = session.step()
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
        if value == "answers":
            for key, answer in session.answers.items():
                print(f"{key}: {answer}")
            continue
        try:
            if value.startswith("hazard "):
                flag = SafetyFlag(value.removeprefix("hazard ").strip())
                # Stop independently of event-history capacity or persistence.
                print("\n" + assess_safety({flag: Presence.PRESENT}).message)
                return 0
            if value.startswith("correct "):
                fields = value.split(maxsplit=2)
                if len(fields) != 3:
                    raise ValueError("Use: correct <question_id> <answer>")
                session = session.correct(fields[1], fields[2])
            else:
                session = session.answer(question.id, value)
        except (ValueError, TypeError) as error:
            print(str(error))


if __name__ == "__main__":
    raise SystemExit(main())
