# AI-7.1.1 decision support and chart relevance

This release updates the existing AI-7 assistant. It adds draft next steps and checklists to the existing conversation, history and export workflow. It does not require a schema migration or new model configuration.

## Request and output

A natural request such as “What should Bawaslu officers do next?” enables 1–3 proposed actions. Each action includes the evidenced finding, proposed step, purpose, suggested role, prerequisite, completion evidence and authority or deadline verification. Complex public guidance, challenges to earlier unsupported claims and explicit intake comparisons use the configured research model. Direct answers and self-contained calculations keep their normal route. Private requests retain their existing private model route. This can increase the cost of complex follow-ups. The provider schema exposes these fields and the application validates them before converting them to independently cited paragraphs. The existing reviewer checks the complete rendered proposal. Invalid fields or missing references cause correction or partial coverage. Without a verified operative authority, the authority field contains a trusted instruction to check the rule, version and trigger. Suggested organisational responsibilities use generic roles when the evidence does not identify a unit. The system does not send drafts, assign cases, change records or make official determinations.

The Next steps and Draft checklist buttons place a follow-up draft in the composer for editing. They preserve the original answer reference, source selection and document versions. Sending still requires the user's normal action. Accepted proposals save and export through the existing answer format. Case assignment, reminders and integrations with external case systems remain future work.

## Evidence rules

Aggregate registration statuses cannot establish which intake categories were rejected, or why. Intake volume cannot establish supervision effectiveness, public trust, dependence on reporting, guilt or the adequacy of field supervision. Suggestions to change operational priorities require an evidenced need. A documented uncertainty can justify a proposed verification step. Any consequential legal step needs verified authority and the applicable trigger and deadline. Suggested responsibilities must be identified as proposals.

The deterministic guard catches the specific unsupported inferences reported by the user. The model reviewer applies the broader evidence rules. Both have limitations. Passing these examples does not guarantee every future conclusion.

## Chart selection

For a temuan/laporan comparison, literal observations in cited evidence and the accepted answer can produce the requested two-category plot without another model call. A pending-registration figure cannot replace that plot. Conflicting or unavailable comparison values lead to partial coverage and no substitute pending card. Other chart types retain the existing observation verification.

Indonesian thousands separators are recognised only in explicit count phrases with matching units. A decimal with a different unit cannot become an integer count. The chart source snapshot does not inherit a reporting cutoff from an unrelated paragraph. Expanded data uses stable label and numeric widths.

## Legal timing completeness

Each indexed statutory timed activity has its own required output field, citation and trigger. The application renders every field before the existing review boundary. This prevents a combined paragraph from silently omitting one of two related deadlines, such as the notice and report-completion periods in Article 24. Existing paragraph-style responses remain readable. A description of a procedure through its follow-up stage does not by itself request an officer action plan.

## QA

The decision profile repeats the natural 5.2D question, the user's comparison follow-up, officer next steps and a draft checklist on fixed excerpts. It also tests an unseen ticket workload, a challenge to a persisted unsupported prior answer, and the natural conversation using live search and actual public pages. Repeated examples use fresh chats. The required comparison must contain both requested categories and values.

The acceptance push runs that profile alongside public, legal, comparison, charts, edges, direct, history, ordinary research and broad research. The release workflow must verify every required profile and the full backend regression at the exact application revision. The packaged application must pass isolated authentication, persistence, visibility and live smoke checks before publication. The owner controls Render deployment.
