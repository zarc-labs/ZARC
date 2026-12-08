# ZARC-RT-034 candidate increment

Independent owner polling and one fault notification per epoch, with missed-activation and overrun tests. The selected native context, notification deadline, approved reaction, physical measurements and independence review remain open. No hardware action or acceptance claim.

## Native virtual execution

The reaction callback now carries a complete fault mask (liveness, deadline, logical, clock and counter) instead of two booleans. The existing native-app Zephyr fixture executes a one-shot independent timer while the monitored thread is blocked, covering absent activation and unfinished work. The monitor is handed to the timer owner and returned through a semaphore. Reaction timestamp and fault mask are recorded with a 1 s fixture timeout; this is virtual development verification, not an approved product response allocation or physical reaction. The native callback interface is changed; repository search found only the existing test call sites before this increment.
