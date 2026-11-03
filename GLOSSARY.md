# Glossary

Language used by the All Fitness API gateway, shared with the Android app and the LLM service.

## Accounts

**User**: A person with an account, identified by email, with a name.
_Avoid_: Account, customer

**Auth Token**: The opaque credential a User presents on every request after registering or logging in. It does not expire; it stops working on logout, account deletion or revocation.
_Avoid_: Session (reserved for Training Session)

**Legal Acceptance**: The version of the terms and data policy a User accepted when registering, and when they accepted it.

**Profile**: A User's physical data, goal, training preferences and nutrition preferences. It does not hold body weight; the current weight is the latest Weight Entry.

**Onboarding**: The first-run flow that ends when the User's first Profile is saved.

## Plans

**Plan**: A Routine or a Diet. A weekly template of seven days, Monday to Sunday, that repeats every week until it changes.

**Active Plan**: The one Routine and the one Diet currently in force for a User. A User has at most one of each.

**Plan Version**: A counter on a Plan that increases every time its content changes in place.

**Regeneration**: Replacing the Active Plan with a newly generated one. The previous Plan is superseded, not edited.
_Avoid_: Refresh, reset

**Routine**: The Plan of training, made of seven Routine Days.
_Avoid_: Workout program

**Routine Day**: One day of a Routine, either a training day with Exercises or a rest day.
_Avoid_: Workout (the LLM service's word for it)

**Exercise**: One movement prescribed on a Routine Day, with sets and either repetitions or a duration.

**Diet**: The Plan of meals, made of seven Diet Days.

**Diet Day**: One day of a Diet, with its Meals and the day's nutrition totals.

**Meal**: One eating occasion on a Diet Day (breakfast, lunch, dinner or snack), served by one Recipe.

**Recipe**: How to prepare a Meal: ingredients with quantities, steps, preparation time and nutrition per serving.

**Nutrition Target**: The daily calories and macronutrients a Diet is generated to meet, derived from the Profile.

**Meal Slot**: A Meal's place in the day (its type) and its share of the day's Nutrition Target, fixed by how many meals per day the Profile asks for.

## Alternatives

**Alternative**: A replacement for a single Exercise or a single Recipe, requested with a reason.

**Proposal**: A generated Alternative that has not been accepted yet. It does not change the Active Plan until accepted, and it expires if not accepted in time or if the Plan it was made for has changed.

## Progress

**Training Session**: The workout a User does on a given date by following that date's Routine Day. It can be finished once per date, even if not every Exercise was completed.
_Avoid_: Workout, session (alone)

**Workout Log**: The record of one date's Training Session: which Exercises were completed and whether the session was finished.

**Today**: The date the User's device reports. The server accepts any date within one day of its own UTC date.

**Weight Entry**: A User's body weight on a date. At most one per date.

**Training Summary**: For one week, the finished Training Sessions against the scheduled ones, plus the Week Streak.

**Scheduled Session**: A training Routine Day falling in a given week under the Routine that was active on that date.

**Week Streak**: The number of consecutive weeks in which finished Training Sessions met the Scheduled Sessions.

## LLM service

**Generation Task**: A request the gateway places on the LLM service's queue, answered by a Generation Result.
