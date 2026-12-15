# Interface conventions for new products

Start with the task the person is trying to finish. Write one example with realistic content and a measurable outcome. Include the slow, empty and failed paths in the first implementation.

## Shared components

For a new React product, start with [shadcn/ui](https://ui.shadcn.com/docs). Add only the components the first flow needs. Give the app one local set of buttons, fields, dialogs, disclosures and feedback messages. Use [semantic CSS variables](https://ui.shadcn.com/docs/theming) for background, foreground, surface, muted text, primary action, destructive action, border, focus ring and radius. Set product colors and type once. In an existing app, apply the same behaviors with its current components or native controls.

| Pattern | Default behavior |
| --- | --- |
| Primary action | Use a short verb that describes the outcome. Keep one visually dominant action per task. |
| Secondary icon | Use a familiar 16–20 px outline icon inside a 44 × 44 px target. Give it a visible focus ring, an accessible name and a tooltip. Use visible text when the meaning could be ambiguous. |
| Rename | Place a pencil beside the title. Replace the title in place. Select the current name, save with Enter or a check mark, discard with Escape or a cross, and return focus to the pencil. |
| Dialog | Label the dialog. Keep focus inside it and return focus to the opener on close. Reserve space for transient controls and errors. Keep the dialog edges, reading position and surrounding actions still during an edit. |
| Disclosure | Give expansion its own target. Keep adjacent actions independently operable. Preserve expansion and scroll on edits. Make truncated text available in full. |
| Waiting or failed save | Keep usable content visible. Prevent duplicate writes. Keep the draft, announce a concise inline error and offer retry. Never rely on color alone. |
| Destructive action | Separate it from routine controls. State what will be lost and offer cancellation before irreversible changes. |

Use a 4 px spacing scale and at least 16 px text in mobile inputs. Respect zoom, keyboard navigation, touch, reduced motion and system contrast preferences. Avoid animating dimensions when a control changes state.

## Before shipping

1. Exercise the primary flow with touch and keyboard at 320 px, a typical phone width and desktop width. Include the longest supported value, a delayed response, an error, a retry and cancellation.
2. Compare the rendered states in WebKit and Chromium. For inline edits, assert the dialog bounds, neighboring content positions, scroll offset and focus in the browser tests. Check that the input and both controls are reachable without horizontal scrolling.
3. Keep the regression test in the project's shared local and CI check. Record the observed result and any device coverage gaps.
