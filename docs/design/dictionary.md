# The lab-os dictionary

One word for each kind of part on a lab-os page, and one name for the parts with no words on them. The builder, the planning session and the coding agents use these words in requests, issues and reports (the builder, 2026-12-02). This file has the kinds and the few names that a page does not show. For every other part, use the words the page shows.

## How to name a part

Use this form: **the [page or window]'s [title] [kind]**.
- The title is the words the page shows on the part. For an icon with no words, use its tooltip.
- Always name the page or window first. The same title is often on two pages:
  - "the hub's Devices panel" is the panel on the hub;
  - "the Command Center's Devices panel" is the list on the left of the Command Center;
  - "the hub's Devices window" opens when you tap the hub's Devices panel.
- Example: "the Command Center's Fit button", "the Focus window's Close button".

**When a name is not clear** (it can name two parts, or it is not in this file or on the page):
- **The planning session** asks the builder in the chat, with the full names of the parts it can be. For example: "The hub's Devices panel or the Command Center's Devices panel?" It writes the issue with the full name only. The builder does not read the issues, so the issue must be clear before it is written.
- **A coding session** asks in its one check at the start of the job (AGENTS.md).
- **An agent that reads a word in "Also called"** below uses the name in the first column.

## How the parts fit together

```
Page            has an address (/command-center); its name is in All Pages
├─ Status Strip a line with statuses (the hub's top line)
├─ Panel        a part with a title that stays on the page
│   └─ list, table, card, button, switch, tab, box
└─ Window       opens over the page; × or Esc closes it
    ├─ Window Bar  its top line: title, Open on…, Stop <robot>, Resume, Back, ×
    └─ a module, or its own panels
```

## The kinds

| Kind | What it is | Examples | Also called (do not use) |
|---|---|---|---|
| **Page** | Everything at one address. Its name is its name in All Pages. A window has no address, so it is not a page. | the hub (`/`), the Command Center (`/command-center`), Arm Control (`/arm-control`) | site, app, screen |
| **Module** | A page for one task. It opens at its own address, or in a window on the hub or the Command Center. | Arm Control, Monitor, SO-101 Monitor, AI Control, Cameras, Training, System Map, Diagnostics | module page, tool, app |
| **Window** | A frame that opens over a page. × or Esc closes it. It holds a module, or its own panels. Name it by its title. | the hub's Arm Control window, the hub's Devices window, the Conversation window, the Command Center's Focus window | modal, popup, dialog, overlay, details page, details view, view |
| **Panel** | A large part of a page or a window, with its own title. It stays where it is. Each panel on a page is different. | the hub's Commits panel, the Command Center's Devices panel and Inspector panel | section, callout, widget, box, area |
| **Card** | A small framed box for one thing (a device, a robot). It is one of many cards of the same shape, usually in a panel. It shows facts, and a press selects or opens it. | the Command Center's device cards, the hub's Device Card, the robot cards on Monitor | tile, item |
| **Button** | A press does one thing once. Name it by its words, or by its tooltip if it is an icon. | Fit, Start All, ⚙ (Settings button), the page buttons in the Command Center's Pages panel | tile, icon, link, chip |
| **Switch** | A button that stays on or off, and shows which. | each robot of May Drive, May start, Select Multiple, each device in the Plays on list | toggle, checkbox |
| **Tab** | A button in a row that chooses which panel or part shows. | the Command Center's Workspace, Devices, Pages and Inspector tabs | |
| **Menu** | A list of choices that drops down under its button. | Power (⏻), Open on…, ⋯ | drop-down, popover |
| **List** | One item on each line. | the Command Center's Activity list | |
| **Table** | Rows with column headings. | the Command Center's device table, the hub's device table | grid |
| **Box** | A place to type words. | Ask Anything, Search | input, field, text field, search bar |
| **Status Strip** | A line with statuses: place, clock, Internet, AI, Muted, Simulated (the test mode). | the hub's top line | top bar, header, status bar, top strip |
| **Window Bar** | The top line of a window: the title, Open on…, the page's STOP and its Resume, Back and ×. | the bar over Arm Control on the hub | title bar, header, top bar |
| **Notice** | A short message that goes away by itself. | "Click for sound" | toast, alert, banner, snackbar |
| **Tooltip** | The words that show when you point at a part. | | hover text, hint |

## Names for parts with no words

| Name | What it is | Also called (do not use) |
|---|---|---|
| **Start Screen** | The full-screen wait screen. A tap starts the hub. | ignition screen, idle screen, lock screen, splash |
| **Core** | The assistant's picture, in the middle of the hub. There are two: **Classic** (rings around a glowing center) and **Helios** (gold and blue plates, rails and light grains around a dark star). ⚙ → This Device → Core chooses one for each device. | orb, rings, assistant, reactor, the circle |
| **Ask Line** | The line under the Core: the Ask Anything box, Send, TALK, Live and History. | ask box, chat bar, input |
| **Answer** | The last answer, under the Ask Line. It fades after about 14 seconds. | reply, subtitle |
| **Live panel** | The small panel at the bottom left of the hub while the live mode is on: the service buttons, the Camera switch, Add a Picture, the cost and End. It stays over an open window. | live bar, call window |
| **Module Buttons** | The framed buttons left and right of the Core. Each opens a module in a window. ⚙ → Buttons Around the Core chooses them. A side with no panels can have a second column of them. | page buttons, app buttons, launcher |
| **Recent Activity log** | The faded lines at the bottom left of the hub: the latest commits and the current step, typed out. It has no title on the page. | typed log, log lines, ticker |
| **Docked Core** | The small Core in the bottom-right corner while a window is open. In VR it stays at the window's corner when you move the window; in VR Arm Control it stays at the lower right of your view. | mini orb, corner core, mini core |
| **Grab Bar** | The thin bar under a window in VR, or under the Ask Line to move the whole hub. Hold the trigger or pinch on it to move the window or the hub. | handle, drag bar |
| **Workspace** | The middle of the Command Center: a card for each device, with its screens. | canvas, stage, wall |
| **Inspector** | The Command Center's right panel, under Pages: the selected items' details and actions. | sidebar, details panel |
| **Focus window** | The Command Center's window for one device: its screens, modules, facts and actions. The ⤢ on a card opens it. | focus modal, focus view, device modal, device popup |
| **Screen Lock** | The Command Center's choice for one device: **Unlocked**, **Visitor Lock** or **Fully Locked**. It keeps the device on its **activity**: what it shows at that moment (a page, a window on the hub, or the hub). | kiosk mode, pin, freeze |
| **Unlock view** | What `/command-center` shows while the Command Center is locked: the PIN field, the number buttons and Stop All. | login page, lock screen |
| **Access window** | The Command Center's window for its own lock: the PIN, Lock After and the cards. The **Access** button opens it. | security settings, PIN dialog |

## The STOP buttons

One rule: a STOP stops exactly what its name says (issue #750, `SAFETY.md` → "Stop").

| Name | What it is | Also called (do not use) |
|---|---|---|
| **Stop All** | The small button in the corner of every page and of the hub, and on the Phone Remote: every robot. In VR: A and X together. | emergency stop, STOP (alone) |
| **Stop <robot>** (Stop so101-white, Stop raspbot1) | The large button on that robot's pages, and on the Window Bar over them: that one robot. With two arms on Arm Control: **Stop both arms**. In VR: A or X. | the arm's STOP, the page's STOP |
| **Stop AI** | The large button on AI Control: everything that an AI does with a robot. | pause the AI |
| **Resume All**, **Resume <robot>**, **Resume AI** | The green button beside a STOP while it is on. It moves nothing. | unlock, start again, continue |
| **May Drive** | The robots that a device may drive, in the Command Center's Inspector: All Robots, or a switch for each robot. | drive permission, teleop permission, can control |
| **AI mode** | What each AI may do with one robot: Default, Auto, Ask or Read-only. In AI Control's Task panel, beside Robot. | permission mode, autonomy |
| **Robot list** | The list at the top of Raspbot Control, Raspbot Monitor and ROS 2 Control that selects the robot of the page. It shows only with two or more robots of the type. In VR: over the left part of the Raspbot window. AI Control's Task panel has one too. | robot menu, robot picker |
| **Right Hand list**, **Left Hand list** | The two lists at the top of Arm Control that select the arm of each hand. They show only with two or more arms. In the headset: in Arm Control's Options. | arm menu, arm picker, left arm switch |
| **AI Control of Robots** | The default AI mode, for each robot without its own. In ⚙ → Robots. | the AI default |
| **Question** | The box in which an AI asks a person before it moves a robot, with Allow and Don't Allow. | approval, prompt, pop-up, dialog |

"STOP" (capital letters) means each of the three.

## Words with one meaning in lab-os

| Word | Meaning | Do not use it for |
|---|---|---|
| **Screen** | A real monitor of a device. A device can have more than one. | a page or a window ("Start Screen" is a name) |
| **Device** | A computer, robot, camera or headset that the brain knows. | a page |
| **Hub** | The page at `/`. | the brain, lab-os |
| **Brain** | The lab-os program that runs on one computer. | the hub |
| **Live mode** | One open call with the assistant: it hears all the time, sees the camera when it is on, and speaks. The hub's Live button starts and ends it. | conversation mode (it waits for each question), the live device list |
| **Speed** | How fast a robot goes now, in percent of its own top speed: the Speed slider on its page. | Max Speed |
| **Max Speed** | The highest that one robot's Speed can be, for a person and for an AI, in percent: a box on the robot's page and in AI Control's Task panel. Each robot has its own. A venue can have another one. | the Speed slider, Top Speed (an old limit) |
| **Venue** | A real place with a name ("Doe Hall Atrium") and only the settings that are different there. Each other setting has its normal value: the lab's. In ⚙ → Venues, **Use** switches to it. The lab itself is no venue: it is "the normal values". | a place (where a brain runs, with its own config folder), a profile, a preset |
| **Visitor Mode** | On or off, on top of any venue. It changes what the hub shows (the visitor cards; Settings and the AI spend hidden), and nothing about a robot. Start it and choose what it shows in ⚙ → Visitor Mode. | Visitor Lock (one device stays on its activity), demo mode, a venue for visitors |
| **Master Max Speed** | One number for all robots, in percent: no robot goes above it. A venue can have another one. A row in ⚙ → Robots. A robot's limit is the lower of its Max Speed and this. | Default Max Speed (there is none) |

## Names in the code

The code keeps some older names. Do not use them in requests, issues or reports.
- `MODULES`, `data-module` and `#module` in the code: the modules and the hub's window that holds one.
- "Details page" in older docs: the window that a fact panel opens ("the hub's Devices window").
- "Focus modal" in older docs: the Focus window.
- "Tile" in older docs: a button or a card.

## Changing this file

Add a word only when it names a kind, or a part with no words on it. When a page shows new words on a part, the page's words win: change this file in the same pull request.
