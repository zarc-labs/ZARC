# SVC-027 — Selected bounded power-loss response

Candidate native software for the isolated benign laboratory scope. The
product owner must allocate an explicit minimum hold-up window, a strictly
smaller operation budget, one selected persistence or quiescence response,
and trusted notification/clock identity. A notification from another epoch
or an untrusted source is refused without executing the operation. One
trusted notification consumes the response opportunity; late admission,
failed operation, time regression and overrun do not cause retries.

The selected operation is copied at binding and immutable for the bound epoch. After the notification has fully completed and the serialized owner has retained or dispositioned its report, the binding may be retired. A callback cannot retire its still-running notification; an unconsumed binding cannot retire. A subsequently admitted policy must use a strictly greater epoch; retired epochs remain in owner storage to refuse replay. A new boot still requires a trusted externally established epoch and recovery policy. The owner samples the clock
before and after the synchronous operation; it admits only when the full
allocated budget remains strictly inside the hold-up window. Reports
distinguish attempted work, callback result, timing validity and uncertain
late completion. The interface does not switch power, create additional
operations, invent sensor measurements or replace missing-notification
storage recovery. The caller must serialize access; callbacks must be
bounded by the target implementation. These candidate timing and one-shot
rules require product approval. No independent or physical acceptance is
asserted. Physical minimum hold-up, notification acquisition, target
persistence and final state require an approved low-voltage lab campaign.

Native unit fixture covers untrusted/stale notification, copied action,
exact admitted work budget, repeated notification, late admission, failure,
overrun and clock regression. Both host and native-core workflow jobs compile
and invoke the test; results require execution at the exact revision.
