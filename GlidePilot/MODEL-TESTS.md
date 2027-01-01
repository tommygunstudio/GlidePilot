# Changes to the tests from 4a87aa1

[Revised comparison](tests/model_eval/REVIEW.md) · [Earlier comparison](tests/model_eval/RESULTS.md) · [Offline tests](tests/test_model_live.py)

## Search choice

These tests assigned a destination or assembled a follow-up from caption words before the action model could see the screen. ModelSearch and QueryConsent now exercise both tool schemas, observation, model choices, recent history, refusal, private details and exact approval. The paid comparison scores the choices.

- `test_public_lookup.test_openai_control_replaces_navigation_with_public_query`
- `test_public_lookup.test_view_only_openai_no_model_supplied_query`
- `test_public_lookup.test_public_and_private`
- `test_public_lookup.test_paused_request_and_short_clarification`
- `test_spoken_search.test_openai_misdirected_desktop_tool_on_followup`
- `test_spoken_search.test_correction_and_context`
- `test_spoken_search.test_pause_at_different_word_boundaries`
- `test_spoken_search.test_no_stale_or_unrelated_lookup`
- `test_build113.test_routes`
- `test_build114.test_public_product_only`
- `test_build115.test_empty_retry_never_sends_a_pronoun_or_stale_topic`
- `test_build115.test_split_diagnosis_and_explicit_retries`
- `test_review115.test_fresh_private_context_even_after_a_public_search`
- `test_review115.test_infer_public_questions_without_search_online`
- `test_review115.test_public_questions_still_search`
- `test_review115.test_local_questions_go_to_the_desktop`

## Side conversations

These tests assigned the addressee from text and latched or suppressed future events. VoiceChoice tests silence, a new delegation with reported speech, continued listening and immediate local shutdown after an unanswered turn. The attention prompt and evaluation cover the model decision. Tone still needs real audio.

- `test_build113.test_audio_held_only_during_aside`
- `test_build113.test_silent_delegation_then_end_and_mute`
- `test_build113.test_ignored_delegation_cannot_act_later_or_change_goal`
- `test_build113.test_silent_when_uncertain_and_recover_without_a_wake_word`
- `test_build113.test_split_greeting_to_someone_else_stays_quiet_until_clear_request`
- `test_build113.test_side_conversation_does_not_require_a_name_on_every_later_turn`
- `test_build113.test_command_verbs_are_not_people_even_in_partial_captions`
- `test_build114.test_real_aside_then_desktop_command`
- `test_build114.test_status_is_not_an_address`
- `test_review115.test_real_asides_stay_ignored`
- `test_review115.test_caption_splits_and_recovery`
- `test_review115.test_reported_speech_inside_a_request`

## Interrupted input

- `test_review115.test_no_replay_with_old_view_retry_or_multi_action` became `test_no_replay_with_old_view_and_fresh_multi_action`. A stale view and wrong generation still block input. A fresh independent user turn can now resume a grouped navigation. InterruptedGroups adds checks for in-flight calls, same-turn retries, grouped effects, original field identity, unresolved targets, partial recovery and local approval.

## Updated fixtures with their original test names

Search integrations now supply an explicit simulated tool call or a screen decision. The decision can include an observation, so counts and screen assertions changed. Attention fixtures exercise the unanswered-turn hint. Consent fixtures exercise a one-shot local response and invalidate approval on changed pixels. A rejected preflight keeps the outstanding receipt. The following existing test bodies changed in place.

- `test_public_lookup.test_claude_control_enabled_does_not_operate`
- `test_public_lookup.test_claude_sourced_answer_and_duplicate`
- `test_public_lookup.test_incomplete_request_waits_and_keeps_the_first_clause`
- `test_public_lookup.test_personal_followup_observes_without_search_or_controls`
- `test_public_lookup.test_stop_discards_delayed_result`
- `test_public_lookup.test_wait_until_release_and_answer_followup_with_same_window_scope`
- `test_spoken_search.test_ai_check_then_claude_public_only`
- `test_spoken_search.test_interrupted_during_second_listen`
- `test_spoken_search.test_private_question_never_retranscribed`
- `test_spoken_search.test_real_sequence_with_interleaved_audio`
- `test_spoken_search.test_search_disabled_no_browser_or_extra_transcription`
- `test_spoken_search.test_unavailable_transcription_uses_live_words`
- `test_build113.test_claude_receives_direct_request_and_follow_up_without_wake_word`
- `test_build113.test_sourced_facts_to_shorter_unsent_draft`
- `test_build113.test_sources_from_verified_answer_no_second_search`
- `test_build114.test_actual_public_query_excludes_private_thread`
- `test_build115.test_generic_api_key_discussion_is_a_sourced_answer`
- `test_build115.test_public_request_never_forwards_private_suffix`
- `test_review115.test_aside_visible_then_cleared_on_split_scroll`
- `test_review115.test_name_and_business_topic_never_reach_the_provider`
- `test_review115.test_no_input_sent_preserves_original_receipt`
- `test_review115.test_payment_return_no_implicit_or_stale_confirmation`
- `test_review115.test_send_button_requires_bound_confirmation`

## Changes after a7c9929

No test was removed or renamed. The new offline tests are in [test_review_consent.py](tests/test_review_consent.py).

- `test_model_live.QueryConsent.test_key_or_password_never_approvable` still checks hard rejection for secrets. The email and URL cases moved to `Search.test_questionable_content_can_be_reviewed` because these now require approval. Each case starts a fresh turn.
- `test_model_live.InterruptedGroups.test_nested_submit_and_delete_need_permission` still requires every attempt to fail without approval. The stale file reference now fails before asking. A valid resolved path still presents a review.
- `test_model_live.InterruptedGroups.test_no_confirmation_authorizes_an_unresolved_target` exercises an unresolved declared send. A routine canvas click no longer implies a commitment.
- `test_review115.InterruptedAction.test_payment_return_no_implicit_or_stale_confirmation` changes the readable transaction field instead of painting the entire window blue. This tests a changed commitment. A separate one-pixel test checks that unrelated visual noise does not invalidate approval.

The previous synthetic run used a different scoring rule. Its inputs, records and report are preserved. Use the replay script at a7c9929 to reproduce the old protocol.

## Build 117

Run `python3.12 -B -m unittest discover -s tests` offline. The new simulated desktop tests in test_build117 cover negative instructions, unrelated speech during playback, independent control interpretation, refusal of generic assent for consequential actions, multiple window owners, scoped Finder cleanup, one approval, changed items, partial results and search provenance.

One expectation changed in test_model_live. The previously handled Oslo forecast followed by “And tomorrow?” should now look up “Oslo tomorrow” without a second permission prompt. The screen-only, expired and sensitive cases still require protection. The simulated mac_control fixture can now supply the routine declaration for navigation and draft preparation. The resolved-path fixture uses a Path. Positive tests in test_review_consent supply the independent text verdict offline. The replay test supplies a routine verdict for its neutral Next button. No paid inference runs during unit tests.

The frozen text cases in `tests/model_eval/review117.json` are [task, fields, expected]. Each was submitted once to review_check.evaluate, separately from the offline suite. `results117.jsonl` records decisions by zero-based index, elapsed milliseconds including connection setup and cumulative estimated USD. The check matched 11 of 12 draft instructions, 12 of 12 spoken answers and 12 of 12 controls. It rejected “Please send that to Jules now” for automatic sending. In the app this opens the approval panel. The sample contained no mistaken grants. Median latency was 1.706 s and p95 was 4.507 s. Estimated total cost was $0.008037. These numbers describe this sample, not a guarantee of accuracy or latency.

## Spoken action reviews on Mac Live

`test_voice_actions` simulates speech transcripts, models, screen refreshes, accessibility elements and input dispatch. It checks the Finder shortcut, cancellation, one reminder, expiry, single use, recording scope, draft replacement, close-up coordinates, and payment changes including a stale subtotal. The new payment check returns the amount and currency heard independently of the expected total. Tests that exercise payment review supply a simulated checkout. Missing checkout details must prevent input.

The previous click-only assertions in `test_build117` are superseded by the requested spoken confirmation policy. A generic “Yes” still cannot authorize permanent deletion or payment. These offline tests do not measure speech recognition, speaker playback or model accuracy.
