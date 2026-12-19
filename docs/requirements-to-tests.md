# Requirements to tests

Each requirement of the specification is listed with the oracle cases that cover it and the test methods that check what a wire case cannot. `tests/test_docs.py` fails if a method named here does not exist, or if a test method exists that is not named here. A mapping shows where a requirement is tested. It does not prove that the tests are complete.

| Requirement | Oracle cases | Test methods |
| --- | --- | --- |
| R01 protocol version, discovery and catalog | W001, W002, W035 to W041 | `test_discover_list_and_call_over_real_pipes`, `test_catalog_mismatch`, `test_catalog_matches_the_published_schemas` |
| R02 fixed tools and argument bounds | W003 to W023 | `test_handlers_are_pure_and_fixed`, `test_closed_schemas` |
| R03 profiles, approval and direct calls | W024 to W034, W050, W051 | `test_no_handler_runs_on_any_refusal`, `test_allowed_calls_run_exactly_once_each_time`, `test_metadata_and_arguments_cannot_grant_anything`, `test_profile_is_fixed_for_the_process` |
| R04 envelope, IDs and notifications | W035 to W051 | `test_identifier_edges`, `test_envelope_faults_never_reflect_input`, `test_metadata_rules`, `test_notifications_have_no_effect` |
| R05 strict parsing and frame limits | W052 to W066 | `test_depth_bound`, `test_integer_bound`, `test_decoder_refusals`, `test_parse_errors_continue_and_never_echo`, `test_frame_size_edges_and_line_endings`, `test_truncated_final_frame_ends_with_exit_2`, `test_frame_cap_counts_invalid_frames_and_notifications` |
| R06 audit and stream separation | W003 to W034, W050, W051, W060 to W066 | `test_fields_order_and_no_request_data`, `test_audit_line_comes_before_the_reply`, `test_audit_failure_gives_no_reply_and_stops`, `test_handler_fault_is_a_fixed_internal_error` |
| R07 client checks, deadlines and cleanup | W001 to W004 | `test_restricted_catalog_and_request_limit`, `test_each_fault_stops_the_session`, `test_faults_found_at_close`, `test_hung_shutdown_is_killed_and_reaped`, `test_odd_types_give_a_fixed_code_not_an_exception`, `test_a_failed_session_refuses_every_later_request`, `test_call_results_must_match_the_fixed_shape_and_texts`, `test_contract_comparison_is_typed` |
| R08 execution boundary and no writes | all 66 | `test_child_command_is_fixed`, `test_child_launch_arguments`, `test_server_opens_no_socket_process_or_writable_file`, `test_documented_commands_write_nothing_and_leak_nothing` |
| R09 isolation and process lifecycle | W065, W066 | `test_parallel_children_do_not_share_profile_or_audit`, `test_command_line_refusals_do_no_work`, `test_demo_never_replaces_existing_output`, `test_exception_inside_a_session_still_reaps_the_child`, `test_killed_client_leaves_no_running_server`, `test_closed_stdout_gives_exit_1_and_nothing_but_audit_on_stderr`, `test_interrupt_exits_quietly`, `test_demo_reports_a_missing_parent_plainly` |
| R10 repeatable demonstrations | W001, W003, W008, W024, W026 to W029, W038, W052 | `test_two_runs_match_each_other_and_the_committed_copies` |
| R11 documentation agrees with the code | all 66 | `test_case_totals`, `test_every_case_on_a_real_child`, `test_readme_diagram_matches_its_source`, `test_readme_excerpt_and_totals_match_the_committed_summary`, `test_counts_stated_in_coverage_document`, `test_codes_and_tools_are_documented`, `test_requirements_matrix_names_only_real_tests_and_covers_every_requirement`, `test_version_and_license`, `test_no_web_address_outside_the_license` |
| R12 privacy, credential and archive gates | none | none; the two scans of the repository's own files run as separate CI jobs |

`tests/privacy_scan.py` and `tests/credential_gate.py` are those two scans. They are not unittest methods.
