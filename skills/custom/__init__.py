# Custom skills directory
# Place your custom .py skill files here.
# Each file should contain a class that inherits from skills.base_skill.BaseSkill
# and has a SKILL_INTENT class attribute mapping to a core.brain.intent_classifier.Intent value.
#
# Example:
#
#   from skills.base_skill import BaseSkill
#   from core.brain.intent_classifier import Intent
#
#   class MySkill(BaseSkill):
#       SKILL_INTENT = Intent.GENERAL_CHAT
#
#       def __init__(self):
#           super().__init__(name="my_skill", offline_capable=True)
#
#       def execute(self, intent_result):
#           return "Hello from my custom skill!"
