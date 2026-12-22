"""Use the same validator and scoring policy as the offline command."""
if __package__:
    from .ai_gate287 import main
else:
    from ai_gate287 import main

if __name__ == "__main__":
    main()
