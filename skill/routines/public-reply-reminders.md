# Public reply reminders

This notification is opt-in and covers public replies/mentions only. Do not inspect private DMs or claim access to them. Reuse activity and thread evidence from the player’s scheduled syncs; do not add a separate read unless the player opted into daytime fast checks.

A reminder may say a thread appears unanswered only when the latest supported public thread read verifies an incoming reply and finds no later response by the player. If the thread is incomplete or coverage is partial, say “new reply spotted; response status unclear” or defer it. Include the author, short excerpt, timestamp, and real thread link. Deduplicate by reply/thread ID, retain pending reminders through send failures, and acknowledge only after delivery, queue until an allowed delivery window if the player is in quiet hours, respect the daily check schedule, and never reply on the player’s behalf.
