# Power Timer ↔ Steam Automation Integration Contract

This document defines the ownership and protection contract introduced in branch `fix/1.6.6-antigravity` (Point 02.4) so Codex can safely integrate Point 01 (**Steam Integration**) automations with the shared **Power Timer** without overwriting, restarting, or cancelling manual timers or timers owned by other automations.

## 1. Persistent record schema (`sleep-timer.json`)

Path: `core.CONF / 'sleep-timer.json'` (atomic write, mode `0600`).

```json
{
  "deadline": 1700000900.0,
  "monotonicDeadline": 12345.67,
  "minutes": 15,
  "action": "shutdown",
  "origin": "automation",
  "ownerId": "steam-downloads-idle-1",
  "ownerLabel": "Steam downloads finished"
}
```

- `origin`: `'manual'` or `'automation'`. Legacy records without `origin` are treated as `'manual'`.
- `action`: omitted for `'suspend'`, `'shutdown'` for shutdown.
- `ownerId`: sanitized string (max 128 chars), stored **only** when `origin == 'automation'`.
- `ownerLabel`: sanitized human-readable string (max 120 chars), stored **only** when `origin == 'automation'`. Never include paths, credentials, or raw identifiers.

## 2. Backend API (`sources/manager_wake.py`)

### Reading status: `sleep_timer_status()`
Returns:
- Inactive: `{'active': False, 'deadline': None, 'minutes': None}`
- Unknown unit state: `{'active': bool, 'unknown': True, 'deadline': None, 'minutes': None}`
- Active:
  ```python
  {
      'active': True,
      'deadline': float,        # Unix epoch seconds
      'minutes': int,           # 1..1440
      'origin': 'manual' | 'automation',
      'timerId': str,           # monotonic target string
      # Present only when action == 'shutdown':
      'action': 'shutdown',
      # Present only when origin == 'automation' and set:
      'ownerId': str,
      'ownerLabel': str,
  }
  ```

### Starting a timer: `start_sleep_timer(minutes, action='suspend', *, automatic=False, origin=None, owner_id=None, owner_label=None)`
- **Manual** (`automatic=False`, `origin='manual'` or omitted): replaces any active timer (manual or automated), records `origin='manual'`, clears `ownerId`/`ownerLabel`.
- **Automation / Steam** (`automatic=True` and/or `origin='automation'`):
  - Always pass a **stable unique `owner_id`** (e.g. `'steam-downloads:<rule-id>'`) and a concise safe `owner_label`.
  - If `timer_state` is `None` (unknown): raises `UserError('Cannot confirm Power Timer status. Retry cancellation before starting a timer.')`.
  - If a timer is **already active** (manual OR another automation): raises `UserError('Power Timer already active.')`. Never overwrites, restarts, or alters it.

### Cancelling a timer: `cancel_sleep_timer(*, automatic=False, owner_id=None)`
- **Manual** (`automatic=False`): stops the shared `bcm-sleep-timer.service` unit unconditionally and removes `sleep-timer.json`.
- **Automation / Steam** (`automatic=True, owner_id=...`):
  - `owner_id` is **required** (non-empty string); otherwise raises `UserError`.
  - If no timer is active and state is known: returns `{'active': False, 'deadline': None, 'minutes': None, 'cancelled': False}`.
  - If state is `unknown`, `origin != 'automation'`, or `ownerId != owner_id`: **does NOT stop the timer** and returns `{**status, 'cancelled': False, 'protected': True}`.
  - Only when `origin == 'automation'` AND `ownerId == owner_id`: stops the unit and returns `{'active': False, 'deadline': None, 'minutes': None, 'cancelled': True}`.

## 3. Remote status payload (`sources/remote_server.py`)

Alongside existing `sleepTimer`, `sleepTimerAction`, and `timerUnknown`, the `status` route now emits:
- `sleepTimerOrigin`: `'manual' | 'automation' | None`
- `sleepTimerMinutes`: `int | None`
- `sleepTimerOwnerLabel`: `str` (only when active, automated, and labeled)

## 4. Integrated behavior

- `sources/manager_wake.py`: ownership metadata & protected cancellation.
- `sources/automation_execution.py`: uses the calling rule ID and label for automatic starts and the same ID for cancellation, including saved aliases and nested routines.
- `sources/remote_server.py`: status payload fields for Power Timer origin/minutes/label.
- `sources/remote_integrations.py` & `sources/automation_config.py`: `include_aliases=False` deduplication in `choices()` with legacy alias resolution in `reviewed_actions()`.
- `remote/public/companion.js`: integrated searchable selectors, baseline-tracked dirty state in `sequenceEditor`.

## 5. Rules for Steam Integration consolidation

1. Do **not** create a second timer unit or parallel countdown file; reuse `manager_wake.start_sleep_timer` / `cancel_sleep_timer` on `bcm-sleep-timer.service`.
2. Allow only a single direct timer step on allFinished+ with fresh whole-queue completion evidence. Use steam-downloads:<rule-id> for start and owner-only cancellation. Cancel on detected new downloads, disabling or removing the rule. A disconnection after start leaves the timer running through expiry. Never require Steam at expiry.
3. Handle `protected=True` and `UserError('Power Timer already active.')` gracefully without retrying destructively.
4. **Remote main menu placement (`remote/public/model.js` & `remote/public/ui.js`)**: During the final merge, keep **Steam** (`steam-library`) immediately after **File Transfer** (`file-transfer`) and before the separator preceding **Displays** (`displays`). Do not add subgroup titles or labels.
