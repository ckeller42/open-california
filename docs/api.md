# API & requirements (from docstrings)

Requirements (`.. req::`) and test cases (`.. test::`) are declared in the
docstrings of the code they describe and are collected here by autodoc, so
traceability is generated from the source, not maintained separately.

## Semantics

```{eval-rst}
.. autofunction:: calictl.semantics.vehicle
.. autofunction:: calictl.semantics.roof
.. autofunction:: calictl.freshness.implausible_water_drop
.. autofunction:: calictl.freshness.settle_water
```

## Daemon state

```{eval-rst}
.. automethod:: calictl.serve.Server._save_last
.. automethod:: calictl.serve.Server._pull_lighting_config
.. automethod:: calictl.serve.Server._forget_unit_state
.. automethod:: calictl.serve.Server._poll_nap
.. automethod:: calictl.serve.Server.__init__
.. autofunction:: tests.test_serve_no_ble.test_no_ble_never_polls_or_supervises
.. autofunction:: tests.e2e.test_link_state.test_serve_no_ble_shows_satellite_pill_and_no_banner
.. autofunction:: calictl.serve.interpret_frames
.. autofunction:: calictl.serve.guard_water
```

## Device / reads

```{eval-rst}
.. autofunction:: calictl.device._read_char_with_retry
.. autofunction:: calictl.device._later_pushes
.. automethod:: calictl.device.CamperDevice._arm
.. automethod:: calictl.device.CamperDevice.read_all
.. automethod:: calictl.device.CamperDevice.actuate
.. automethod:: calictl.device.CamperDevice.actuate_roof
.. automethod:: calictl.device.CamperDevice._session
.. automethod:: calictl.device.CamperDevice._subscribe_all
.. automethod:: calictl.device.CamperDevice._actuate_on
.. autoclass:: calictl.device.PersistentSession
  :members:
.. autoclass:: calictl.device.RoofStream
```

## Protocol codec

```{eval-rst}
.. autofunction:: calictl.protocol.check_value
```

## Control frames

```{eval-rst}
.. autofunction:: calictl.control._airheater
.. autofunction:: calictl.control._int_range
.. autofunction:: calictl.control._cooler
.. autofunction:: calictl.control._lighting
.. automodule:: calictl.postcheck
  :no-members:
.. autofunction:: calictl.postcheck.set_check
.. autofunction:: calictl.control.command_precondition
.. autofunction:: calictl.control.commit_for
.. autofunction:: calictl.control.preface_for
.. autofunction:: calictl.control.next_wakeup_epoch
.. autofunction:: calictl.control.wakeup_request
.. autofunction:: calictl.semantics.lighting_config
.. autofunction:: calictl.semantics.lighting_reports_state
.. autofunction:: calictl.semantics.lighting_merge
.. autofunction:: calictl.semantics.wakeup_config
.. automodule:: tests.test_lighting_commands
.. autofunction:: tests.test_web_serve.test_wakeup_write_is_not_latched_only_the_units_own_frames_are
.. autofunction:: tests.test_web_serve.test_a_pushed_unit_frame_latches_the_lighting_config
.. autofunction:: tests.test_web_serve.test_wakeup_edit_pulls_the_config_with_request_config_then_proceeds
.. autofunction:: tests.test_web_serve.test_unpair_then_pair_another_unit_forgets_the_old_units_config
.. autofunction:: tests.test_web_serve.test_unpair_takes_the_daemon_off_the_old_unit
.. autofunction:: tests.test_web_serve.test_unpair_mid_flow_keeps_the_unit
.. autofunction:: tests.test_web_serve.test_poll_door_contact_echo_keeps_the_active_profile
.. autofunction:: tests.test_web_serve.test_confirm_waits_past_the_rising_zones_first_frame
.. autofunction:: tests.e2e.test_gui.test_favourite_save_is_not_an_activation
```

## Sinks (InfluxDB)

```{eval-rst}
.. autofunction:: calictl.semantics.flatten
```

## Automation

```{eval-rst}
.. automodule:: calictl.thermostat
  :no-members:
.. autofunction:: calictl.thermostat.heater_state
.. autofunction:: calictl.thermostat._rdiv
.. autofunction:: calictl.thermostat.control
.. autofunction:: calictl.thermostat.track
.. autofunction:: calictl.thermostat.initial_state
.. autofunction:: calictl.thermostat.step
.. autofunction:: calictl.thermostat.blocked
.. autofunction:: calictl.thermostat.eta
.. autofunction:: tests.e2e.test_thermostat_card.test_eta_line
.. autofunction:: tests.test_thermostat.test_cold_cabin_raises_level
.. autofunction:: tests.test_thermostat.test_rising_cabin_steps_down_before_the_target
.. autofunction:: tests.test_thermostat.test_no_step_down_below_the_target
.. autofunction:: tests.test_thermostat.test_cooling_below_the_target_goes_to_level_10
.. autofunction:: tests.test_thermostat.test_van_replay_holds_and_reaches_level_10
.. autofunction:: tests.test_thermostat.test_van_replay_2026_11_22_kick_and_fast_step_down
.. autofunction:: tests.test_thermostat.test_cooling_max_is_a_kick_that_keeps_the_pi_state
.. autofunction:: tests.test_thermostat.test_kick_holds_level_10_then_returns_to_the_demand_or_the_level_before
.. autofunction:: tests.test_thermostat.test_a_cabin_that_still_cools_kicks_again
.. autofunction:: tests.test_thermostat.test_above_the_target_a_step_down_ignores_the_dwell
.. autofunction:: tests.test_thermostat.test_overheat_and_hot_hold_come_before_the_kick
.. autofunction:: tests.test_thermostat.test_a_kick_ends_when_the_heater_is_not_at_level_10
.. autofunction:: tests.test_thermostat.test_a_late_level_10_still_gets_the_whole_kick
.. autofunction:: tests.test_thermostat.test_steady_fall_of_0_3_k_per_5_min_reaches_the_threshold
.. autofunction:: tests.test_thermostat.test_step_sends_level_10_on_a_cooling_cabin_inside_the_dwell
.. autofunction:: tests.test_thermostat.test_step_keeps_the_kick_in_line_with_the_level_sent
.. autofunction:: tests.test_thermostat.test_heater_state_table
.. autofunction:: tests.test_thermostat.test_auto_from_off_sends_runtime_level_power_in_order
.. autofunction:: tests.test_thermostat.test_adopt_goes_to_demand
.. autofunction:: tests.test_thermostat.test_takeover_below_the_target_sends_no_lower_level
.. autofunction:: tests.test_thermostat.test_resume_takes_over_a_heating_heater_after_a_reboot
.. autofunction:: tests.test_thermostat.test_resume_waits_for_its_inputs_and_drops_on_an_off_heater
.. autofunction:: tests.test_thermostat.test_night_preset_on_an_off_heater_is_unchanged
.. autofunction:: tests.test_thermostat.test_night_start_presets_level_and_waits
.. autofunction:: tests.test_thermostat.test_night_waits_30s_of_continuous_then_adopts
.. autofunction:: tests.test_thermostat.test_night_unconfirmed_panel_start_keeps_waiting
.. autofunction:: tests.test_thermostat.test_night_wait_ends_quietly
.. autofunction:: tests.test_thermostat.test_waiting_user_off_stops_what_runs
.. autofunction:: tests.test_thermostat.test_waiting_user_off_stale_heater_stops_later
.. autofunction:: tests.test_thermostat.test_waiting_target_change_no_second_preset
.. autofunction:: tests.test_thermostat.test_night_skips_warm_refusal
.. autofunction:: tests.test_thermostat.test_continuous_hold_at_min_level_instead_of_stop
.. autofunction:: tests.test_thermostat.test_running_still_stops_when_too_warm
.. autofunction:: tests.test_thermostat.test_panel_off_during_night_ends_quietly
.. autofunction:: tests.test_thermostat.test_panel_off_during_pending_level_ends_quietly
.. autofunction:: tests.test_thermostat.test_blocked_codes
.. autofunction:: tests.test_thermostat.test_blocked_uses_known_frames
.. autofunction:: calictl.automation.auto_camper_restore_decide
.. autoclass:: calictl.automation.AutoCamper
  :members: step, set_enabled, snapshot, to_state_dict, load
.. automodule:: calictl.observer
  :no-members:
.. autoclass:: calictl.observer.CampingObserver
  :members: observe, on_push, poll_interval
.. automodule:: calictl.firmware
  :no-members:
.. autofunction:: calictl.firmware.write_snapshot
.. autofunction:: calictl.firmware.changed
.. automodule:: calictl.anchors
  :no-members:
.. autofunction:: calictl.anchors.check
.. automodule:: calictl.session
  :no-members:
.. autoclass:: calictl.web._NoResolveHTTPServer
  :no-members:
.. autofunction:: calictl.web.ux_batch
.. autofunction:: calictl.web.state_etag
.. autoclass:: calictl.session.SessionSupervisor
  :members: attach, live_session, note_activity, set_mode, claim_intent, nudge, supervise, mode
```

## Tests

```{eval-rst}
.. autofunction:: tests.test_calictl.test_vehicle_decode_char_1004
.. autofunction:: tests.test_calictl.test_airheater_control_frame
.. autofunction:: tests.test_calictl.test_airheater_timer_time_matches_app_frame
.. autofunction:: tests.test_calictl.test_airheater_timer_start_and_cancel_match_app_frames
.. autofunction:: tests.test_calictl.test_roof_position_name_and_infopopup_alert
.. autofunction:: tests.test_calictl.test_water_stale_latch_guard
.. autofunction:: tests.test_calictl.test_water_ramp_debounce
.. autofunction:: tests.test_calictl.test_cli_set_check_all_rows
.. autofunction:: tests.test_calictl.test_cooler_quiet_mode_and_schedule_frames
.. autofunction:: tests.test_web_serve.test_serve_state_meta_offline_online_and_persistence
.. autofunction:: tests.test_mock_integration.test_read_all_heartbeat_refreshes_stale_read
.. autofunction:: tests.test_mock_integration.test_read_all_read_after_subscribe_wins_over_stale_push
.. autofunction:: tests.test_mock_integration.test_read_all_later_notify_overrides_the_read
.. autofunction:: tests.test_mock_integration.test_read_all_lighting_config_push_never_replaces_the_read
.. autofunction:: tests.test_mock_integration.test_lighting_applies_without_preamble
.. autofunction:: tests.test_automation.test_no_loop_full_cycle_engine_shed_then_park_then_refused
.. autofunction:: tests.test_automation.test_autocamper_step_restores_via_injected_actuate
.. autofunction:: tests.test_web_serve.test_observer_logs_transitions_and_bursts_on_engine_start
.. automodule:: tests.test_control_extra
.. automodule:: tests.realstack.rig
.. automodule:: tests.test_persistent_session
.. automodule:: tests.test_roof
.. automodule:: tests.test_history
.. autofunction:: tests.e2e.test_gui.test_roof_press_released_while_queued_never_leaves
.. autofunction:: tests.e2e.test_gui.test_roof_press_still_held_when_its_turn_comes_is_sent
.. autofunction:: tests.e2e.test_gui.test_roof_hidden_tab_ends_the_hold
.. autofunction:: tests.e2e.test_first_setup.test_new_code_keeps_polling_past_a_stale_poll
.. autofunction:: tests.e2e.test_satellite.test_unpair_shows_only_while_no_flow_runs
.. autofunction:: tests.e2e.test_thermostat_card.test_stopping_shows_the_held_stop_and_a_tap_asks_for_auto
.. autofunction:: tests.e2e.test_gui.test_wakeup_light_time_and_switch_reach_the_unit
.. autofunction:: tests.e2e.test_gui.test_door_contact_switch_round_trips
.. autofunction:: tests.e2e.test_gui.test_front_door_lights_switch_follows_the_unit_screen
.. autofunction:: tests.e2e.test_gui.test_all_lights_master_stays_on
.. autofunction:: tests.e2e.test_gui.test_favourite_save_then_activate
.. autofunction:: tests.e2e.test_gui.test_favourite_tiles_are_a_b_c_d_mapped_to_1_5_6_7
.. autofunction:: tests.e2e.test_gui.test_favourite_tile_tap_activates_and_empty_tiles_are_disabled
.. autofunction:: tests.e2e.test_gui.test_lighting_functions_and_settings_are_collapsed_with_a_summary
.. autofunction:: tests.e2e.test_gui.test_wakeup_areas_use_the_t7_labels_and_ranges
.. autofunction:: tests.e2e.test_gui.test_wakeup_areas_are_a_vertical_checkbox_list
.. autofunction:: tests.e2e.test_gui.test_door_contact_row_hidden_on_grand_california
.. autofunction:: tests.e2e.test_satellite.test_controls_are_live_and_post_calictls_command_shape
.. autofunction:: tests.e2e.test_satellite.test_a_command_is_confirmed_from_the_units_own_state
.. autofunction:: tests.e2e.test_satellite.test_an_unconfirmed_write_is_watched_across_the_reconnect
.. autofunction:: tests.e2e.test_satellite.test_wakeup_card_is_live_and_sends_the_browsers_wall_clock
.. autofunction:: tests.e2e.test_satellite.test_rest_card_says_why_and_reconnects
.. autofunction:: tests.e2e.test_satellite.test_planned_redial_is_quiet
.. autofunction:: tests.e2e.test_satellite.test_auto_camper_toggle_on_a_firmware_that_reports_it
.. autofunction:: tests.e2e.test_satellite.test_victron_readings_on_the_energy_screen
.. autofunction:: tests.e2e.test_satellite.test_govee_readings_on_the_vehicle_screen_and_tile
.. autofunction:: tests.e2e.test_satellite.test_a_low_sensor_battery_badges_the_vehicle_tile
.. autofunction:: tests.e2e.test_satellite.test_sensors_card_shows_only_unknown_types
.. autofunction:: tests.e2e.test_satellite.test_a_display_name_replaces_the_alias_everywhere_it_is_shown
.. autofunction:: tests.e2e.test_thermostat_card.test_the_sheet_names_thermometers_by_their_display_name
.. autofunction:: tests.e2e.test_satellite.test_diagnostics_screen_polls_the_diag_state_only_while_open
.. autofunction:: tests.e2e.test_satellite.test_an_unchanged_state_costs_a_304
.. autofunction:: tests.e2e.test_satellite.test_wizard_pairs_the_satellite
.. autofunction:: tests.e2e.test_satellite.test_wizard_over_the_setup_hotspot_via_app
.. autofunction:: tests.e2e.test_pwa.test_offline_reload_shows_the_last_state
.. autofunction:: tests.e2e.test_pwa.test_a_changed_shell_offers_a_reload
.. autofunction:: tests.e2e.test_pwa.test_no_worker_and_no_saved_state_on_an_insecure_origin
.. autofunction:: tests.e2e.test_pwa.test_satellite_app_opens_offline
.. autofunction:: tests.e2e.test_pwa.test_a_restored_snapshot_connects_then_goes_live
.. autofunction:: tests.e2e.test_link_state.test_asleep_van_shows_the_amber_banner
.. autofunction:: tests.e2e.test_link_state.test_backend_down_turns_red_at_15_s_and_recovers
.. autofunction:: tests.e2e.test_link_state.test_unpaired_never_says_not_paired_not_asleep
.. autofunction:: tests.e2e.test_gui.test_session_pill_shows_busy_then_a_persistent_error
.. autofunction:: tests.e2e.test_satellite.test_beacons_carry_views_controls_values_errors
.. autofunction:: tests.e2e.test_satellite.test_a_control_without_a_value_omits_the_key_and_a_number_is_a_string
.. autofunction:: tests.e2e.test_satellite.test_secrets_never_reach_a_beacon
.. autofunction:: tests.e2e.test_first_setup.test_the_wifi_step_restores_a_backup_file
.. autofunction:: tests.test_web.test_ux_control_value_is_optional_printable_ascii_up_to_32
.. automodule:: tests.e2e.test_satsettings
.. automodule:: tests.e2e.test_satsettings_sensors
.. automodule:: tests.e2e.test_satsettings_lora
.. autofunction:: tests.test_web.test_ux_beacon_recorded_any_content_type
.. autofunction:: tests.test_web.test_api_state_etag_ignores_the_ticking_members_and_answers_304
.. autofunction:: tests.test_state_etag_parity.test_the_ticking_members_are_the_same_on_calictl_and_the_satellite
.. autofunction:: tests.test_influx_fields.test_serve_backend_ux_logs_and_writes
.. autofunction:: tests.test_influx_fields.test_ux_points_identical_events_of_one_beacon_stay_distinct
.. autofunction:: tests.test_device.test_actuate_arms_then_writes
.. autofunction:: tests.test_device.test_actuate_roof_stops_at_limit_position
.. autofunction:: tests.test_device.test_actuate_roof_release_interrupts_the_inter_frame_wait
.. autofunction:: tests.test_web_serve.test_roof_press_arriving_after_its_own_release_never_moves
.. autofunction:: tests.test_web_serve.test_roof_late_press_is_refused_also_when_its_release_ended_an_earlier_move
.. autofunction:: tests.test_web_serve.test_roof_new_press_supersedes_a_pending_press
.. autofunction:: tests.test_web_serve.test_roof_new_press_stops_a_running_move
.. autofunction:: tests.test_web_serve.test_supervise_releases_session_when_ui_idle
.. autofunction:: tests.test_web_serve.test_poll_nap_shortens_only_while_watched_on_a_held_session
.. autofunction:: tests.test_web_serve.test_roof_move_skips_the_session_warmup
.. autofunction:: tests.test_web_serve.test_roof_move_reuses_a_live_session
.. autofunction:: tests.test_mock_integration.test_roof_move_runs_inside_the_live_session_with_the_heartbeat_ticking
.. autofunction:: tests.test_mock_integration.test_roof_opens_and_closes_on_the_mock_with_the_heartbeat_ticking
.. autofunction:: tests.test_mock_integration.test_roof_release_while_the_press_waits_on_the_lock_never_moves
.. autofunction:: tests.test_mock_integration.test_standalone_roof_stop_without_a_session_has_no_arm_delay
.. autofunction:: tests.test_mock_integration.test_roof_auto_stops_at_the_limit_inside_the_live_session
.. autofunction:: tests.test_mock_integration.test_roof_view_streams_stop_frames_and_a_press_continues_the_counter
.. autofunction:: tests.test_mock_integration.test_roof_checklist_then_a_fresh_press_moves_through_serve
.. autofunction:: tests.test_mock_integration.test_roof_view_lapses_without_a_refresh
.. autofunction:: tests.test_mock_integration.test_roof_view_leave_ends_a_held_move_with_stop
.. autofunction:: tests.test_firmware_anchors.test_firmware_snapshot_captures_raw_frames
.. autofunction:: tests.test_firmware_anchors.test_anchors_flag_implausible_decode
.. autofunction:: tests.test_web_serve.test_web_server_binds_without_reverse_dns
```

## Docs gate

```{eval-rst}
.. automodule:: tools.docs_touched
.. autofunction:: tests.test_docs_touched.test_runtime_change_needs_docs_or_a_reason
.. automodule:: tools.gen_features
.. autofunction:: tests.test_features_page.test_features_page_is_fresh_and_reader_clean
.. autofunction:: tests.test_docs_style.test_reader_pages_follow_the_style_rules
.. automodule:: tests.test_diagram_reqs
```

## CI gate

```{eval-rst}
.. autofunction:: tests.test_ci_workflow.test_ci_ok_waits_for_every_required_job
.. autofunction:: tests.test_ci_workflow.test_ci_ok_runs_always_and_fails_on_failure_or_cancelled
```

## Cross-language codec

```{eval-rst}
.. automodule:: tools.gen_codec_vectors
.. automodule:: tools.gen_semantics_vectors
.. automodule:: tools.gen_control_vectors
.. automodule:: tools.gen_c_dict
.. automodule:: tools.wifi_consts
.. automodule:: tests.test_codec_vectors
.. automodule:: tests.test_codec_parity
.. automodule:: tests.test_semantics_js_parity
.. automodule:: tests.test_gen_c_dict
.. automodule:: tests.test_finding_artifact_sync
.. automodule:: tests.test_app_bundle
.. automodule:: tests.test_control_vectors
.. automodule:: tests.test_wifi_consts
.. automodule:: tests.test_ports_parity
```

## BLE trace recorder + replay (real-unit evidence for the mock)

```{eval-rst}
.. automodule:: calictl.trace
  :members:
.. automodule:: tools.trace_compare
  :members:
.. automodule:: tests.test_trace
.. automodule:: tests.test_trace_compare
.. automodule:: tests.test_ios_trace
.. automodule:: tests.test_mock_fidelity
.. automodule:: tools.capture_diff
.. automodule:: tests.test_app_recordings
```

## Daemon logging

```{eval-rst}
.. automodule:: calictl.log
  :members:
.. automodule:: tests.test_log
```

## Guided pairing

```{eval-rst}
.. automodule:: calictl.pairing
.. automodule:: calictl.pairing_bluez
.. automodule:: tests.test_pairing_sm
.. automodule:: tests.test_pairing_runner
.. automodule:: tests.test_pairing_bluez_transport
.. automodule:: tests.test_pairing_link
.. autofunction:: tests.test_web_serve.test_pairing_start_waits_for_an_in_flight_ble_operation
```

## Firmware

```{eval-rst}
.. automodule:: tests.firmware.test_pairing_sm_parity
.. automodule:: tests.firmware.test_runner_fake
.. automodule:: tests.firmware.test_session_fake
.. automodule:: tests.firmware.test_control_parity
.. automodule:: tests.firmware.test_host_e2e
.. automodule:: tests.firmware.test_sdkconfig_gatt_server
.. automodule:: tests.firmware.test_json
.. automodule:: tests.firmware.test_wifi_sm_parity
.. automodule:: tests.firmware.test_http_core
.. automodule:: tests.firmware.test_captive_dns
.. automodule:: tests.firmware.test_web_handlers
.. automodule:: tests.firmware.test_net_host
.. automodule:: tests.firmware.test_web_e2e
.. automodule:: tests.firmware.test_pairing_web_e2e
.. automodule:: tests.firmware.test_control_e2e
.. automodule:: tests.firmware.test_qemu_boot
.. automodule:: tests.firmware.test_qemu_ota
.. automodule:: tests.firmware.test_qemu_web
.. automodule:: tests.firmware.test_qemu_flog
.. automodule:: tests.firmware.test_qemu_flog_full
.. automodule:: tests.firmware.test_ota
.. automodule:: tests.firmware.test_ota_verify_e2e
.. automodule:: tests.firmware.test_time
.. automodule:: tests.firmware.test_sdlog
.. automodule:: tests.firmware.test_partitions
.. automodule:: tests.firmware.test_diag
.. automodule:: tests.firmware.test_auto_camper_parity
.. automodule:: tests.firmware.test_thermostat_parity
.. automodule:: tests.firmware.test_auto_camper_e2e
.. automodule:: tests.firmware.test_thermostat_e2e
.. automodule:: tests.firmware.test_thermostat_run
.. automodule:: tests.firmware.test_pi_wake_e2e
.. automodule:: tests.firmware.test_ble_exp
.. automodule:: tests.firmware.test_ble_mode_e2e
.. automodule:: tests.firmware.test_battery
.. automodule:: tests.firmware.test_sensors
.. automodule:: tests.firmware.test_sensors_parity
.. automodule:: tests.firmware.test_sensors_e2e
.. automodule:: tests.firmware.test_energy
.. automodule:: tests.firmware.test_lora
.. automodule:: tests.firmware.test_lora_setup
.. automodule:: tests.firmware.test_lora_aead
.. automodule:: tests.firmware.test_lora_cmd
.. automodule:: tests.firmware.test_lora_esp_sim
.. automodule:: tests.firmware.test_lora_scenarios
.. automodule:: tests.firmware.test_hil_plumbing
.. automodule:: tests.firmware.test_hub
.. automodule:: tests.firmware.test_hub_run
.. automodule:: tests.test_hub_topics
.. automodule:: tests.test_gen_lora_dict
.. automodule:: tests.test_lora_setup_js
.. automodule:: tests.test_ttn_js
.. automodule:: tests.test_hub_js
.. automodule:: tests.e2e.test_remote_app
.. automodule:: tests.e2e.test_remote_setup
.. automodule:: tests.e2e.test_remote_hub
.. automodule:: tools.build_remote
.. automodule:: tests.test_build_remote
.. automodule:: calictl.esp_ingest
.. automodule:: tests.test_esp_ingest
.. automodule:: tests.test_esplab_sensors_setup
.. automodule:: tests.test_esplab_bench
.. automodule:: tests.test_camper_dashboard
.. automodule:: tests.test_wifi_sm_ref
.. automodule:: tests.test_web_strings
.. automodule:: tests.test_ux_gallery_esp_fixtures
.. automodule:: tests.firmware.test_ap_identity
.. automodule:: tests.firmware.test_display_model
.. automodule:: tests.test_display_font
.. automodule:: tests.test_display_touch
.. automodule:: tests.test_fw_flash_safety
.. automodule:: tests.test_esp_shot
.. automodule:: tools.esplab.soak_report
.. automodule:: tests.test_soak_report
.. automodule:: tools.esplab.ble_exp_report
.. automodule:: tests.test_ble_exp_report
```

## Fake unit peripheral (Bumble, shared by the app lab + pairing tests)

```{eval-rst}
.. automodule:: tools.fake_unit_peripheral
.. automodule:: tests.test_fake_unit_peripheral
```

## App icons (PWA and the iPhone app)

```{eval-rst}
.. automodule:: tools.make_pwa_icons
.. automodule:: tests.test_ios_app_icon
```
