# Cabin thermostat: controller algorithm

```{warning}
**Experimental. Ships disabled.** The cabin thermostat is an experimental feature of the ESP
satellite. The firmware ships with the feature switch off (kv `th_on`, missing = off). While the
switch is off, every AUTO request gets `AUTO_REFUSED_DISABLED` and an idle satellite sends nothing. If the owner
switches the feature off while a session is active, the satellite still sends one stop for it.
The gains are not tuned for every van. The heater unit's own safety functions stay in control.
```

This page describes how the thermostat decides, formula by formula. {doc}`firmware` ("Cabin
thermostat") describes the feature, the card, the API, the reason codes and the SD log.

The decision is pure integer code with no clock of its own:

- `calictl/thermostat.py` is the Python authority (`R_THERMOSTAT_STATE`, `R_THERMOSTAT_CONTROL`,
  `R_THERMOSTAT_SESSION`, `R_THERMOSTAT_NIGHT`, `R_THERMOSTAT_ETA`).
- `firmware/components/cali_core/thermostat.c` is its C twin (`R_FW_THERMOSTAT_DECIDE`). Generated
  vectors (`tests/vectors/thermostat.json`, `tests/firmware/test_thermostat_parity.py`) keep the two
  equal bit for bit.
- `firmware/components/cali_core/thermostat_run.c` runs the decision on the satellite
  (`R_FW_THERMOSTAT_RUN`): it collects the inputs, sends the commands and computes the time to
  target.

The citations on this page name the C function (`file:function`). The Python function of the same
name does the same computation.

## Units and rounding

| Quantity | Unit | Example |
|---|---|---|
| Temperature (`t_ref`, `t_out`, `target`, `band_*`, `overheat`) | centi-degrees C | 2000 = 20.00 °C |
| Rate (`rate`, `cool_rate`) | centi-degrees C per minute | 5 = 0.05 K/min |
| Demand, integrator, {term}`feed-forward <outside compensation>` (`u`, `i`, `p`, `u_out`, `hyst`) | milli-levels | 4673 = level 4.673 |
| Heater level | level 1 to 10 | |
| Time (`now`, `dt_ms`, `*_ms`) | ms | 60000 = 1 min |
| Second battery (`batt2_dv`, `batt_min_dv`) | 0.1 V | 119 = 11.9 V |

All divisions use one rounding rule, half away from zero (`thermostat.c:rdiv`):

$$
\operatorname{rdiv}(a, b) = \operatorname{sgn}(a\,b)\,\left\lfloor \frac{\lvert a\rvert}{\lvert b\rvert} + \frac{1}{2} \right\rfloor
$$

Products are computed in 64 bits. In the formulas below, $[x]_0$ is $x$, or 0 when $x$ is
"none" (`CALI_THERMO_NONE`).

## Inputs

`thermostat_run.c:inputs` fills one `cali_thermo_in_t` for each step.

| Input | Source | Meaning |
|---|---|---|
| `ref` | the Govee with the alias `ref` (`temp_c`) | the reference thermometer: the controller regulates on it |
| `backup` | the Govee with the alias `backup` | the controller uses it while the reference has no valid reading |
| `out` | the Govee with the alias `out` | the outside thermometer for the feed-forward (only with `outside_on`) |
| `heater`, `heater_age_ms` | the stored 1702 frame and its age | the heater state and level |
| `link_ready` | `cali_session_ready()` | the session can send |
| `camping_on`, `shore_on` | 1202 `State` = 1; 1602 `StateLandAfs` = 1 or 2 | the entry check "camping mode or shore power" |
| `ignition_on` | `cali_ac_ignition()`: 1 on, 0 off, -1 unknown | the entry check "ignition off" |
| `batt2_dv` | 1602 `UTwoBattBemAfs` | the second battery voltage |
| `known_*` | the last-known 1202, 1602 and 1004 frames, also of an earlier link | `status.blocked` only |
| `request` | the owner: AUTO or OFF, one step only | |
| `cmd_what`, `cmd_result` | the last command of the previous batch and its result | |

### Thermometer readings

A reading that is not plausible reaches the step as no reading (`thermostat_run.c:plausible`).
With $v$ the new reading, $v_\mathrm{last}$ the last accepted reading of the same alias, and
$\Delta t$ the time between the two in ms, a reading is plausible when both conditions are true:

$$
\begin{aligned}
&\mathtt{T\_MIN} \le v \le \mathtt{T\_MAX}, && \mathtt{T\_MIN} = -4000,\ \mathtt{T\_MAX} = 6000 \\
&\lvert v - v_\mathrm{last}\rvert \cdot 60000 \le \mathtt{T\_RATE\_PER\_MIN} \cdot \max(\Delta t,\ 60000), && \mathtt{T\_RATE\_PER\_MIN} = 300
\end{aligned}
$$

The first reading of an alias has no rate check. These limits are compile-time constants, not
settings. A plausible reading is valid when it is not too old (`thermostat.c:valid`):

$$
\mathrm{valid}(r) \iff r\ \text{present} \ \wedge\ r.\mathtt{value} \ne \text{none} \ \wedge\ r.\mathtt{age\_ms} \le \mathtt{stale\_after\_ms}\ (600000)
$$

The outside value that the controller uses (`thermostat.c:cali_thermo_step`):

$$
\mathtt{t\_out} =
\begin{cases}
\mathtt{out.value} & \text{if } \mathtt{outside\_on} \wedge \mathrm{valid}(\mathtt{out}) \\
\text{none} & \text{otherwise}
\end{cases}
$$

### Heater state

`thermostat.c:cali_thermo_heater_state` reduces the 1702 frame to one state. The first row that
matches gives the state:

| Condition | State |
|---|---|
| no frame, or `heater_age_ms` > `heater_stale_ms` (180000) | `UNKNOWN` |
| `Installed` = 0 | `FAULT` (error code -1, "not installed") |
| `ErrorCode` = 4 | `LOCKED` |
| `ErrorCode` = 5 | `BLOCKED` |
| `ErrorCode` ≠ 0, or `FaultTriggerBit` set | `FAULT` |
| `PermanentOperation` set | `CONTINUOUS` |
| `NormalOperation` set | `RUNNING` |
| `OperationModeAirHeater` = 3 | `TIMER_ARMED` |
| otherwise | `OFF` |

`HeatingLevel` 1 to 10 is the current level `cur_level`. Any other value is "no level".

## Modes

The session state has five modes. The mode is not stored: after a boot it is `OFF`, or `STOPPING`
when a stop waited before the boot ([A stop that waits](#a-stop-that-waits)).

````{spec} Thermostat modes
:id: S_FW_THERMOSTAT_STATES
:links: R_FW_THERMOSTAT_DECIDE, R_FW_THERMOSTAT_RUN, R_FW_THERMOSTAT_API

```mermaid
stateDiagram-v2
    [*] --> OFF
    [*] --> RESUME: boot with th_auto = 1 (R_FW_THERMOSTAT_RUN)
    RESUME --> AUTO: heater heating, checks pass (AUTO_RESUMED)
    RESUME --> WAITING: heater heating, night, not continuous (AUTO_RESUMED)
    RESUME --> OFF: 10 min without inputs (resume dropped)
    RESUME --> OFF: heater known and off, or an owner request (resume dropped)
    OFF --> AUTO: AUTO request, checks pass, no safety stop held (START, ADOPT_RUN, ADOPT_CONTINUOUS)
    OFF --> WAITING: AUTO request with night, heater not continuous, no safety stop held
    WAITING --> AUTO: continuous heating held night_confirm_ms (ADOPT_CONTINUOUS)
    WAITING --> OFF: NIGHT_WAIT_ENDED, fault, owner OFF with link and fresh heater
    WAITING --> STOPPING: owner OFF, link down or heater stale
    AUTO --> DEGRADED: no valid thermometer (REFERENCE_LOST)
    DEGRADED --> AUTO: a valid thermometer again (AUTO_ON, BACKUP_SELECTED, REFERENCE_SELECTED)
    AUTO --> OFF: run ended, fault, foreign change, or a stop sent
    DEGRADED --> OFF: run ended, fault, foreign change, or a stop sent
    AUTO --> STOPPING: owner OFF with link down or heater stale, safety stop with link down
    DEGRADED --> STOPPING: owner OFF with link down or heater stale, safety stop with link down
    STOPPING --> OFF: link and fresh heater (stop sent, STOP_DROPPED, RUN_ENDED)
    STOPPING --> STOPPING: AUTO request refused (AUTO_REFUSED_NO_LINK), owner OFF ignored
    %% BUG: a reboot in STOPPING boots to OFF with no stop: the heater runs on (th_auto is 0 in STOPPING)
    %% BUG: an owner AUTO in STOPPING is refused (nearly always) and dropped, and the old OFF runs when the link returns
```
````

Known bug: a reboot in `STOPPING` loses the waiting stop, and the heater runs on ([open issue](https://github.com/ckeller42/open-california/issues/593)).

Known bug: an owner AUTO in `STOPPING` is refused and dropped, and the old OFF runs when the link returns ([open issue](https://github.com/ckeller42/open-california/issues/596)).

| Mode | Meaning |
|---|---|
| `OFF` | The thermostat does not control. A stop command can still wait for its readback. |
| `AUTO` | The controller sets the level from the active thermometer. |
| `DEGRADED` | No valid thermometer. The level goes to `min_level` and stays there. |
| `STOPPING` | A stop is due, but the link is down or the heater state is stale. The stop waits. |
| `WAITING` | Night start: the satellite waits for {term}`Dauerbetrieb` that the owner starts at the panel. |

A stop sends `power off`, or `permanent off` for continuous heating (`thermostat.c:stop`). When
the stop can go out at once, the mode is `OFF` with the stop pending. When it cannot, the mode is
`STOPPING` and the satellite keeps a snapshot of the heater. When the link is back and the heater
state is fresh, the satellite stops the heater only if it still matches that snapshot. A heater
that stopped meanwhile gives `RUN_ENDED` or `CONTINUOUS_ENDED`; a heater that changed gives
`STOP_DROPPED`.

While a safety stop (`OVERHEAT`, `TARGET_EXCEEDED_AT_MIN_LEVEL`, `BATTERY_LOW`, `DISABLED`) is
pending or waits in `STOPPING`, an AUTO request gets `STOPPING` and does nothing. A valid AUTO
request drops the owner's own stop (`USER_OFF`) only while the mode is `OFF` with that stop
pending. In `STOPPING`, an AUTO request is refused, because the checks need the link and a fresh
heater, which is the same condition that keeps `STOPPING` alive; the request is not kept, and the
owner's old stop goes out when the link returns. `RESUME` is not a mode of its own: it is `OFF`
with the resume after a boot waiting (`thermostat_run.c`, at most 10 min). A reboot in `STOPPING`
boots to `OFF` without the stop, because the mode is not stored and `th_auto` is 0 in `STOPPING`.
The last two points are known bugs.

### A stop that waits

`STOPPING` is a stop that is owed. These rules keep it owed until it is sent, and let the owner's
last request win:

- **A reboot keeps the stop.** When `STOPPING` begins, the runner stores the snapshot and the
  cause in kv `th_stop` (`thermostat_run.c:step`). It erases the record when no stop is owed any
  more: the stop was sent and read back, the heater changed or stopped meanwhile, or an owner AUTO
  replaced the owner's stop. After a boot with the record, the mode is `STOPPING` with that
  snapshot and cause, also with the feature switch off, and no resume runs
  (`thermostat_run.c:cali_thermo_run_init`). The step then does the same snapshot check as before
  the boot. The runner writes the record only when `STOPPING` begins and erases it once.
- **An owner AUTO waits for the link.** In `STOPPING` the link is down or the heater state is
  stale, so the entry checks 2 and 3 would refuse every AUTO request. While the owner's own stop
  (`USER_OFF`) waits, an AUTO request waits for a ready link and a fresh heater state as long as
  that stop waits (`thermostat_run.c:cali_thermo_run_tick`). Then the step runs the entry checks.
  When they pass, AUTO replaces the stop and takes the heater over. When one fails, the step gives
  its `AUTO_REFUSED_*` reason, and the owner's stop is sent at the next step. A reboot drops an
  AUTO request that waits, as from `OFF`; the stored stop then runs.
- **An owner OFF confirms the stop.** An OFF request in `STOPPING` sends nothing new: the stop
  already waits, and the step gives `STOPPING`. An OFF after an AUTO that waits ends that wait,
  so the stop is sent when the link is back.
- **A safety stop is never replaced.** An AUTO request gets `STOPPING` and does nothing, as above.

### Entry checks

An AUTO request from `OFF` or `STOPPING` runs these checks in this order
(`thermostat.c:refusal`). The first check that fails gives the reason, and the satellite sends
nothing:

1. The feature switch is on. Else `AUTO_REFUSED_DISABLED`.
2. The link is ready. Else `AUTO_REFUSED_NO_LINK`.
3. The heater state is not `UNKNOWN`. Else `AUTO_REFUSED_STALE_HEATER`.
4. The heater is installed. Else `AUTO_REFUSED_NOT_INSTALLED`.
5. The heater state is not `FAULT`, `LOCKED` or `BLOCKED`. Else `AUTO_REFUSED_FAULT`.
6. The heater state is not `TIMER_ARMED`. Else `AUTO_REFUSED_TIMER_ARMED`.
7. Camping mode is on, or shore power is connected. Else `AUTO_REFUSED_NO_CAMPING`.
8. The ignition is off (`ignition_on` = 0; unknown fails). Else `AUTO_REFUSED_IGNITION`.
9. The reference has a valid reading. Else `AUTO_REFUSED_NO_REFERENCE`.
10. Without night mode, with the heater `OFF`: $\mathtt{ref.value} \le \mathtt{target} + \mathtt{band\_hi}$.
    Else `AUTO_REFUSED_WARM`. A start in a warm cabin would soon stop again (a burner short
    cycle).

`thermostat.c:cali_thermo_blocked` runs the checks 4 to 9 on the last heater frame (whatever its
age) and on the `known_*` inputs. `GET /api/thermostat` shows the result, without the
`AUTO_REFUSED_` prefix, as `status.blocked`.

### Order of one step

`thermostat.c:cali_thermo_step` applies these rules in this order. The first rule that returns
gives the reason of the step.

1. A pending command: check the readback, the result and the verify window (`verify_ms`, 10000).
   A command that is not applied after one resend ends AUTO (`NOT_APPLIED`,
   `START_NOT_CONFIRMED`). A level change that the satellite did not send ends AUTO
   (`FOREIGN_CHANGE`, `RUN_ENDED`, `CONTINUOUS_ENDED`).
2. Mode `WAITING`: the night wait ([Night mode](#night-mode)).
3. The owner request, or a resume after a boot. An OFF while the mode is `AUTO` or `DEGRADED`
   stops the heater (`USER_OFF`, or `DISABLED` when the feature switch went off). The stop records its cause
   (`pending.why`) as `DISABLED` in the second case, but the step still returns `USER_OFF` (or
   `STOPPING` while the stop waits for the link).
4. Mode `STOPPING`: the stop waits for the link and a fresh heater state.
5. Faults: `ErrorCode` 1 is a normal stop (`BATTERY_LOW`). Any other fault ends AUTO without a
   command (`FAULT_<n>`, `LOCKED`, `HEATER_UNKNOWN`). A stale heater state sends nothing and keeps
   AUTO (`HEATER_UNKNOWN`).
6. A change by someone else, while no own command is pending: AUTO ends (`FOREIGN_CHANGE`).
7. The second battery: $\mathtt{batt2\_dv} < \mathtt{batt\_min\_dv}$ (119) for at least
   `batt_hold_ms` (300000) is a normal stop (`BATTERY_LOW`).
8. The heater ended by itself: AUTO ends (`RUN_ENDED`, `CONTINUOUS_ENDED`).
9. Thermometer validity: switch to the other valid thermometer (`BACKUP_SELECTED`,
   `REFERENCE_SELECTED`), else mode `DEGRADED` with level `min_level` (`REFERENCE_LOST`). A valid
   thermometer in `DEGRADED` returns to `AUTO` (`AUTO_ON`).
10. The control law ([The control step](#the-control-step)).

## The control step

The control law runs once per `period_ms` (60000). It does not run while a command waits for its
result (`thermostat.c:cali_thermo_step`, rule 10):

$$
\text{run control} \iff \neg\,\text{pending} \ \wedge\ \mathtt{now} - \mathtt{last\_ctl\_ms} \ge \mathtt{period\_ms}
$$

The step time is $\mathtt{dt\_ms} = \mathtt{now} - \mathtt{last\_ctl\_ms}$. The function
`thermostat.c:control` then computes the demand and the level as follows. The controller is a
{term}`PI controller` with an outside {term}`feed-forward <outside compensation>`, a
{term}`lead` on the cabin rate, and {term}`anti-windup`.

### Rate and lead

A step that comes more than three periods late is a gap:

$$
\mathtt{gap} \iff \mathtt{dt\_ms} > 3 \cdot \mathtt{period\_ms}
$$

The rate is the smoothed rise of the active thermometer per minute (`thermostat.c:control`). Each
step moves it one third of the way to the latest rise:

$$
\mathtt{rate} \leftarrow
\begin{cases}
0 & \text{if } \mathtt{t\_prev} = \text{none} \ \vee\ \mathtt{gap} \\
\mathtt{rate} + \operatorname{rdiv}\!\left(\operatorname{rdiv}\!\left((\mathtt{t\_ref} - \mathtt{t\_prev}) \cdot 60000,\ \mathtt{dt\_ms}\right) - \mathtt{rate},\ 3\right) & \text{if } \mathtt{dt\_ms} > 0 \\
\mathtt{rate} & \text{if } \mathtt{dt\_ms} = 0
\end{cases}
$$

The error uses the cabin temperature `CALI_THERMO_LEAD_MIN` minutes ahead (the lead):

$$
e = \mathtt{target} - \mathtt{t\_ref} - \mathtt{LEAD\_MIN} \cdot \mathtt{rate}, \qquad \mathtt{LEAD\_MIN} = 5
$$

The cabin keeps warming for minutes after a lower level. With the lead, a cabin that still rises
fast steps down before it reaches the target. The limits `OVERHEAT` and
`TARGET_EXCEEDED_AT_MIN_LEVEL` and the rules with `band_lo` use `t_ref` itself, not the lead.

### Proportional part and feed-forward

$$
p = \operatorname{rdiv}(\mathtt{kp} \cdot e,\ 100), \qquad \mathtt{kp} = 1500 \text{ milli-level per °C}
$$

$$
\mathtt{u\_out} =
\begin{cases}
\min\!\left(\max\!\left(\operatorname{rdiv}\!\left(\mathtt{ka} \cdot \max(0,\ \mathtt{target} - \mathtt{t\_out}),\ 100\right),\ 0\right),\ \mathtt{u\_out\_max}\right) & \text{if } \mathtt{t\_out} \ne \text{none} \\
\text{none} & \text{otherwise}
\end{cases}
$$

with `ka` = 100 milli-level per °C and `u_out_max` = 3000 milli-level. The feed-forward is zero
when the outside is at or above the target.

### Bumpless outside-sensor change

A {term}`bumpless` change keeps the demand continuous. When the outside reading appears or
disappears while the heater level is known, the outside share
moves into the integrator, so that the demand does not jump (`thermostat.c:control`). With
$\mathtt{u\_out}^{-}$ the feed-forward of the previous step:

$$
i \leftarrow i + [\mathtt{u\_out}^{-}]_0 - [\mathtt{u\_out}]_0
\quad \text{if } \mathtt{cur\_level} \ne \text{none} \ \wedge\ \left(\mathtt{u\_out}^{-} = \text{none}\right) \ne \left(\mathtt{u\_out} = \text{none}\right)
$$

After that, `u_out` follows the outside temperature. When `outside_on` is set but no valid outside
reading exists, a step that sends nothing gives `OUTSIDE_INACTIVE` instead of `HOLD`.

### Integrator and anti-windup

The demand before the integration is $u_\mathrm{old} = p + i + [\mathtt{u\_out}]_0$. The
integrator is frozen in a gap, and while the demand is outside the level range with the error
pushing further out (anti-windup):

$$
\mathtt{frozen} \iff \mathtt{gap} \ \vee\ \left(u_\mathrm{old} < 1000 \cdot \mathtt{min\_level} \wedge e < 0\right) \ \vee\ \left(u_\mathrm{old} > 10000 \wedge e > 0\right)
$$

$$
i \leftarrow i + \operatorname{rdiv}\!\left(\mathtt{ki} \cdot e \cdot \mathtt{dt\_ms},\ 100 \cdot 60000\right) \quad \text{if } \neg\,\mathtt{frozen}, \qquad \mathtt{ki} = 50 \text{ milli-level per °C per minute}
$$

The lower bound is `min_level` (default 1), not 0. Without it, a warm cabin at the minimum level
would wind the integrator far below level 1, and the controller would react late when the cabin
cools again. A target change keeps the integrator: $p$ follows the new target at once.

### Demand and level

$$
u = p + i + [\mathtt{u\_out}]_0
$$

$$
L = \min\!\left(\max\!\left(\operatorname{rdiv}(u,\ 1000),\ \mathtt{min\_level}\right),\ 10\right)
$$

$L$ is the wanted level. Before the decision rules below, `control` checks the limits and the
cooling kick, in this order.

### Limits

$$
\mathtt{OVERHEAT} \iff \mathtt{t\_ref} > \mathtt{target} + \mathtt{overheat}, \qquad \mathtt{overheat} = 400
$$

The hot hold starts when the heater is at the minimum level and the cabin is above the band, and
it resets when that is no longer true:

$$
\mathtt{hot} \iff \mathtt{cur\_level} = \mathtt{min\_level} \ \wedge\ \mathtt{t\_ref} > \mathtt{target} + \mathtt{band\_hi}, \qquad \mathtt{band\_hi} = 200
$$

$$
\mathtt{TARGET\_EXCEEDED\_AT\_MIN\_LEVEL} \iff \mathtt{hot\_since\_ms} \ne \text{none} \ \wedge\ \mathtt{now} - \mathtt{hot\_since\_ms} \ge \mathtt{hot\_hold\_ms}\ (900000)
$$

Both limits stop the heater and end AUTO. With continuous heating the satellite cannot start the
heater again, so it does not stop: it sends `min_level` instead (`HOLD_AT_MIN_LEVEL`).

### Cooling kick (`COOLING_MAX`)

The air heater regulates itself on its own sensor. At a low level it can stop burning: a control
pause, with no fault and the run still on. A cabin that cools below the target means that the
heater does not heat. Then the controller sends level 10 at once, also inside the dwell time and
the hysteresis:

$$
\mathtt{cooling} \iff \mathtt{t\_ref} < \mathtt{target} \ \wedge\ \mathtt{rate} \le -\mathtt{cool\_rate}, \qquad \mathtt{cool\_rate} = 5
$$

- `cur_level` < 10: the controller returns level 10 (`COOLING_MAX`). It stores the level before
  the kick (`kick_from`) and the start of the kick (`kick_since_ms`).
- `cur_level` = 10: the reason is `HOLD`. There is no step down from full heat while the cabin
  cools. During a kick, the kick starts again (`kick_since_ms` = now).

The kick counts from the readback that shows level 10, not from the send. The integrator, the
demand and the rate continue as computed: the kick does not change them. A kick lasts only while
the heater is at 10. It holds for `kick_ms` (300000):

$$
\mathtt{now} - \mathtt{kick\_since\_ms} < \mathtt{kick\_ms} \implies \mathtt{HOLD}
$$

When the kick ends, the level goes at once (no dwell time, no hysteresis) to

$$
L \leftarrow \max(L,\ \mathtt{kick\_from})
$$

So the level never falls below the level before the kick. The smoothing rounds: a steady fall
settles one count short of its real rate. With the default `cool_rate` 5, a steady fall of 6
centi-°C per minute (0.3 K in 5 minutes) settles at a rate of -5 and starts a kick.

### Decision rules

Without a kick, and with a known `cur_level`, the controller holds the level (`HOLD`) when one of
these conditions is true (`thermostat.c:control`):

$$
\begin{aligned}
&L = \mathtt{cur\_level} \\
\vee\ &\left(L < \mathtt{cur\_level} \ \wedge\ \mathtt{t\_ref} < \mathtt{target} - \mathtt{band\_lo}\right) && \text{no step down while cold, } \mathtt{band\_lo} = 30 \\
\vee\ &\lvert u - 1000 \cdot \mathtt{cur\_level} \rvert < 500 + \mathtt{hyst} && \text{hysteresis, } \mathtt{hyst} = 500 \\
\vee\ &\left(\mathtt{now} - \mathtt{last\_change\_ms} < \mathtt{min\_dwell\_ms} \ \wedge\ \neg\left(L < \mathtt{cur\_level} \wedge \mathtt{t\_ref} \ge \mathtt{target}\right)\right) && \text{dwell, } \mathtt{min\_dwell\_ms} = 300000
\end{aligned}
$$

Otherwise the controller returns $L$ (`LEVEL_UP` or `LEVEL_DOWN`). With an unknown `cur_level`
it returns $L$ at once (`LEVEL_UP`). The rules mean:

- {term}`Hysteresis`: the demand must be at least $500 + \mathtt{hyst}$ = 1000 milli-levels away
  from the current level.
- {term}`Dwell <Dwell time>`: at least `min_dwell_ms` between two level changes. At or above the
  target a step down does not wait for the dwell time: the cabin keeps rising while a high level
  waits.
- No step down while the reference is more than `band_lo` below the target. A lower level would
  send the heater into its control pause while the cabin is still cold.
- There is no limit on the size of one step. A level change can go from 6 to 1 in one step.

`cali_thermo_step` sends the returned level only when it differs from `cur_level` and the link is
ready. When it sends nothing, it restores `last_change_ms`, so the dwell time does not start again.
It also restores the kick state, but only when `control` returned a level that was not sent. A
`HOLD` returns no level, so its kick-state updates stay: during continued cooling at level 10,
`kick_since_ms` is set to now without a write.

### Bumpless switch of the thermometer

When the controller switches between reference and backup, or returns from `DEGRADED`, or the owner
switches back to the reference, `thermostat.c:track` sets the integrator so that the demand equals
the current level:

$$
i = 1000 \cdot \mathtt{cur\_level} - \operatorname{rdiv}\!\left(\mathtt{kp} \cdot (\mathtt{target} - \mathtt{t\_ref}),\ 100\right) - [\mathtt{u\_out}]_0
$$

`track` also sets `t_prev` to none and `rate` to 0, and it ends a kick. So the next step has no
lead, and its $p$ uses $e = \mathtt{target} - \mathtt{t\_ref}$, the same as in this formula.

### Start and takeover

At an AUTO entry the controller state starts with $i = 0$, $\mathtt{u\_out} = 0$,
$\mathtt{rate} = 0$ and no `t_prev`. `control` runs once with $\mathtt{dt\_ms} = 0$ and no
`cur_level`. So the first wanted level is (`thermostat.c:cali_thermo_step`,
`thermostat.c:takeover`):

$$
L_0 = \min\!\left(\max\!\left(\operatorname{rdiv}\!\left(\operatorname{rdiv}(\mathtt{kp} \cdot (\mathtt{target} - \mathtt{t\_ref}),\ 100) + [\mathtt{u\_out}]_0,\ 1000\right),\ \mathtt{min\_level}\right),\ 10\right)
$$

When the reference is above `target + overheat`, $L_0$ is `min_level`.

- **Heater off** (`START`): the satellite sends `runtime` (`runtime_min`, 120), `level` $L_0$ and
  `power on`, in this order. `last_change_ms` is the start time, so the first level change waits
  for the dwell time.
- **Heater running or continuous** (`ADOPT_RUN`, `ADOPT_CONTINUOUS`, `AUTO_RESUMED`): the satellite
  sends `level` $L_0$ only when it differs from the current level. One exception keeps the heater
  out of its pause: when $\mathtt{t\_ref} < \mathtt{target} - \mathtt{band\_lo}$ and
  $L_0 < \mathtt{cur\_level}$, the satellite keeps `cur_level` and calls `track` with it.

## Worked example

Default settings. The target is 2000 (20.00 °C). The heater runs at level 6. The last level change
was 6 minutes ago. The previous step stored $\mathtt{t\_prev} = 1945$, $\mathtt{rate} = 30$,
$i = 2000$ and $\mathtt{u\_out} = 1200$. Now, one period later ($\mathtt{dt\_ms} = 60000$), the
reference reads 1985 and the outside thermometer reads 800.

$$
\begin{aligned}
\text{latest rise} &= \operatorname{rdiv}((1985 - 1945) \cdot 60000,\ 60000) = 40 \\
\mathtt{rate} &= 30 + \operatorname{rdiv}(40 - 30,\ 3) = 30 + 3 = 33 \\
e &= 2000 - 1985 - 5 \cdot 33 = -150 \\
p &= \operatorname{rdiv}(1500 \cdot (-150),\ 100) = -2250 \\
\mathtt{u\_out} &= \min(\max(\operatorname{rdiv}(100 \cdot 1200,\ 100),\ 0),\ 3000) = 1200 \quad \text{(no change, no bumpless shift)} \\
u_\mathrm{old} &= -2250 + 2000 + 1200 = 950 \\
\mathtt{frozen} &: 950 < 1000 \wedge e < 0 \implies i \text{ stays } 2000 \\
u &= 950 \\
L &= \min(\max(\operatorname{rdiv}(950,\ 1000),\ 1),\ 10) = 1
\end{aligned}
$$

The decision rules: $L \ne 6$. The reference 1985 is not below $2000 - 30 = 1970$, so the "no step
down while cold" rule does not hold. $\lvert 950 - 6000\rvert = 5050 \ge 1000$. 6 minutes is more
than the dwell time. The result is `LEVEL_DOWN` to level 1, and the satellite sends `level 1`. The
cabin is still 0.15 K below the target, but it rises 0.33 K per minute: the lead predicts about
21.5 °C.

The same step with the reference at 1740 and $\mathtt{t\_prev} = 1700$ gives $e = 95$,
$p = 1425$, $u_\mathrm{old} = 4625$ (not frozen), $i = 2000 + \operatorname{rdiv}(50 \cdot 95 \cdot 60000,\ 6000000) = 2048$,
$u = 4673$ and $L = 5$. The reference 1740 is below 1970, so the controller holds level 6
(`HOLD`).

## Night mode

With the setting `night`, an AUTO request prepares a night of continuous heating that the owner
starts at the panel. The satellite never starts {term}`Dauerbetrieb` itself. The entry check 10
(`AUTO_REFUSED_WARM`) does not apply.

- Heater `CONTINUOUS`: AUTO takes it over at once (`ADOPT_CONTINUOUS`).
- Heater `OFF`: the satellite sends only `level` $L_0$, so the panel starts at that level. The mode
  is `WAITING`. A failed `level` is not sent again.
- Heater `RUNNING`: the mode is `WAITING` without a command.

The wait ends at $\mathtt{wait\_until\_ms} = \mathtt{now} + \mathtt{night\_wait\_ms}$ (300000).
In `WAITING` the satellite sends nothing but a stop. With $\mathtt{cont\_since\_ms}$ the first
step that saw `CONTINUOUS` before the end of the wait, AUTO takes over when a heater frame read
`night_confirm_ms` (30000) later still shows it (`thermostat.c:cali_thermo_step`, rule 2):

$$
\mathtt{now} - \mathtt{heater\_age\_ms} - \mathtt{cont\_since\_ms} \ge \mathtt{night\_confirm\_ms}
$$

A cached frame does not confirm. Without continuous heating, the wait ends with
`NIGHT_WAIT_ENDED` at `wait_until_ms`. In `WAITING` the runner steps every
$\min(\mathtt{CALI\_THERMO\_WAIT\_STEP\_MS},\ \mathtt{period\_ms})$, with
`CALI_THERMO_WAIT_STEP_MS` = 5000 (`thermostat_run.c:cali_thermo_run_tick`). The control law still
runs only once per `period_ms`.

## Resume after a restart

The runner stores one flag, kv `th_auto` (`thermostat_run.c:step`):

$$
\mathtt{th\_auto} = \mathtt{th\_on} \wedge \left(\mathtt{resume} \vee \mathtt{mode} \in \{\mathtt{AUTO}, \mathtt{DEGRADED}, \mathtt{WAITING}\}\right)
$$

It writes the flag only when it changes. After a boot with `th_on` and `th_auto` set,
`resume` is set (`thermostat_run.c:cali_thermo_run_init`). The runner wakes and holds the link
and steps on each new 1702 frame. The step (`thermostat.c:cali_thermo_step`, rule 3) then does
one of these:

- Heater state `UNKNOWN`, or the heater heats and an entry check fails: the resume waits.
- The heater heats (`RUNNING` or `CONTINUOUS`) and all entry checks pass: the step acts as an
  owner AUTO request, with the reason `AUTO_RESUMED`.
- The heater does not heat: the resume ends. The satellite never starts the heater after a boot.

After `CALI_THERMO_RESUME_WAIT_MS` (600000) the runner drops the resume, and AUTO stays off. An
owner request or the feature switch off also ends the resume. A stop stored in kv `th_stop`
comes first: the boot starts in `STOPPING` and does not resume ([A stop that waits](#a-stop-that-waits)).

## Time to target

While the mode is `AUTO`, the active thermometer is valid, and the heater is `RUNNING` or
`CONTINUOUS`, the runner keeps up to `ETA_N` = 12 samples of the active thermometer, at least
60000 ms apart (`thermostat_run.c:eta_update`). Each sample carries the time of its reading, not
the time of the step. The runner drops the oldest samples while the window is longer than
`CALI_THERMO_ETA_WINDOW_MS` (600000) and more than one sample is left. Leaving `AUTO`, or a switch
of the active thermometer, clears the samples.

With $s_0$ the oldest sample and the reading of this step as the newest point:

$$
\mathtt{span\_ms} = t_\mathrm{now} - t_0, \qquad
\mathtt{rise} = \mathtt{t\_ref} - T_0, \qquad
\mathtt{gap} = \mathtt{target} - \mathtt{t\_ref}
$$

`thermostat.c:cali_thermo_eta` gives no estimate when one of these conditions is true:

$$
\mathtt{span\_ms} < 360000 \ \vee\ \mathtt{gap} \le 50 \ \vee\ \mathtt{rise} \cdot 60000 < 5 \cdot \mathtt{span\_ms}
$$

The constants are `CALI_THERMO_ETA_MIN_SPAN_MS` (6 min, longer than the heater's dead time),
`CALI_THERMO_ETA_NEAR` (0.5 K) and `CALI_THERMO_ETA_MIN_RATE` (0.05 K per minute). Otherwise the
estimate in seconds is a straight line:

$$
\mathtt{eta\_s} = \operatorname{rdiv}\!\left(\mathtt{gap} \cdot \mathtt{span\_ms},\ \mathtt{rise} \cdot 1000\right)
$$

The run time left comes from the 1702 field `RunningTimeinAction` (minutes), less the age of the
frame. At night, or without that field, there is no run time limit ($\mathtt{rem\_s}$ = none):

$$
\mathtt{rem\_s} = \max\!\left(0,\ 60 \cdot \mathtt{RunningTimeinAction} - \left\lfloor \mathtt{heater\_age\_ms} / 1000 \right\rfloor\right), \qquad
\mathtt{eta\_ends\_first} = \mathtt{rem\_s} \ne \text{none} \ \wedge\ \mathtt{eta\_s} > \mathtt{rem\_s}
$$

Example: 1.2 K rise in 9 minutes, 3 K to go: $\operatorname{rdiv}(300 \cdot 540000,\ 120 \cdot 1000) = 1350$ s,
about 22 minutes. The line is optimistic near the target, because the controller lowers the level
there, and it does not know the after-heat.

## Settings and constants

The settings are the `cfg` keys of `GET /api/thermostat` (`cali_thermo_cfg_t`, defaults in
`CALI_THERMO_DEFAULTS`). This table lists the keys that the formulas above use. {doc}`firmware`
("Settings") lists all of them.

| Key | Default | Unit | Used in |
|---|---|---|---|
| `period_ms` | 60000 | ms | control period, gap |
| `kp` | 1500 | milli-level per °C | $p$, `track` |
| `ki` | 50 | milli-level per °C per minute | integrator |
| `ka` | 100 | milli-level per °C | `u_out` |
| `u_out_max` | 3000 | milli-level | `u_out` cap |
| `hyst` | 500 | milli-level | hysteresis |
| `min_dwell_ms` | 300000 | ms | dwell |
| `band_hi` | 200 | centi-°C | hot hold, `AUTO_REFUSED_WARM` |
| `hot_hold_ms` | 900000 | ms | `TARGET_EXCEEDED_AT_MIN_LEVEL` |
| `overheat` | 400 | centi-°C | `OVERHEAT` |
| `min_level` | 1 | level | level range, anti-windup, `DEGRADED` |
| `stale_after_ms` | 600000 | ms | thermometer validity |
| `heater_stale_ms` | 180000 | ms | heater state `UNKNOWN` |
| `batt_min_dv` | 119 | 0.1 V | second battery stop |
| `batt_hold_ms` | 300000 | ms | second battery stop |
| `verify_ms` | 10000 | ms | command readback |
| `runtime_min` | 120 | min | `START` |
| `night_wait_ms` | 300000 | ms | night wait |
| `night_confirm_ms` | 30000 | ms | night confirm |
| `band_lo` | 30 | centi-°C | no step down while cold, takeover |
| `cool_rate` | 5 | centi-°C per minute | cooling kick |
| `kick_ms` | 300000 | ms | kick length |

The target (`target`) is 500 to 3000 in steps of 50, default 2000. These values are compile-time
constants, not settings:

| Constant | Value | Where |
|---|---|---|
| `CALI_THERMO_LEAD_MIN` | 5 min | lead |
| `T_MIN`, `T_MAX` | -4000, 6000 centi-°C | `thermostat_run.c:plausible` |
| `T_RATE_PER_MIN` | 300 centi-°C per minute | `thermostat_run.c:plausible` |
| `CALI_THERMO_ETA_WINDOW_MS` | 600000 ms | time to target |
| `CALI_THERMO_ETA_MIN_SPAN_MS` | 360000 ms | time to target |
| `CALI_THERMO_ETA_MIN_RATE` | 5 centi-°C per minute | time to target |
| `CALI_THERMO_ETA_NEAR` | 50 centi-°C | time to target |
| `ETA_N` | 12 samples | `thermostat_run.c:eta_update` |
| `CALI_THERMO_WAIT_STEP_MS` | 5000 ms | step interval in `WAITING` |
| `CALI_THERMO_LINK_WAIT_MS` | 30000 ms | an AUTO request waits for the link and a fresh 1702 frame |
| `CALI_THERMO_RESUME_WAIT_MS` | 600000 ms | resume after a boot |
