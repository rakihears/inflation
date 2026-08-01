# SpecKit Companion Integration Guide

This document describes how to connect the SpecKit Companion extension to the **India Economic Observatory (uninflate)** project within the Google Antigravity IDE.

---

## 1. Extension Location and Paths
The SpecKit Companion extension is installed in the IDE's local extensions directory:
*   **Extension Directory:** `C:\Users\lenov\.antigravity-ide\extensions\alfredoperez.speckit-companion-0.24.0-universal`
*   **Capabilities (Skills):** `C:\Users\lenov\.antigravity-ide\extensions\alfredoperez.speckit-companion-0.24.0-universal\dist\features\skills`
*   **Capabilities (Workflows):** `C:\Users\lenov\.antigravity-ide\extensions\alfredoperez.speckit-companion-0.24.0-universal\dist\features\workflows`

---

## 2. Connecting the Extension to the Project

To link the SpecKit sidebar with the Antigravity autonomous agent backend, follow these integration steps:

### A. Injecting Capabilities (Skills & Workflows)
Antigravity reads instruction files from the project's `.agents/` folder. Copy the capabilities directly from the extension to your project:
1. Copy the contents of the extension's `dist/features/skills` directory into your project's `.agents/skills/` directory.
2. Copy the contents of the extension's `dist/features/workflows` directory into your project's `.agents/workflows/` directory.

### B. Alternative Command Bootstrap
If you prefer not to copy files manually, you can open the Antigravity chat panel and issue this bootstrap instruction:
> *"Can you convert all the .gemini/commands into their respective Markdown files as .agent/workflows?"*

---

## 3. Spec-Driven Development (SDD) Workflow

Once connected, you can manage and build features via the SpecKit Companion sidebar in the IDE:

```
[ Specify ]  --->  [  Plan   ]  --->  [  Tasks  ]  --->  [ Implement ]
Define what        Technical design     Parallel check     Antigravity
to build           & documentation      lists created      writes code
```

1. **Step 1: Specify**
   * Click the SpecKit icon in the IDE sidebar.
   * Click the `+` button in the sidebar to open the **Create Spec** panel.
   * Enter your requirement descriptions and select **SpecKit Companion** from the workflow dropdown.
   * Click **Create Spec**.

2. **Step 2: Plan**
   * The UI will move to the **Plan** phase.
   * Review the generated architecture maps and data models.
   * Click **Generate Tasks** at the bottom footer.

3. **Step 3: Tasks**
   * Audit the checklist of granular engineering tasks.
   * Click **Implement Tasks** (or run `/speckit.implement` in the chat) to hand execution over to the Antigravity agent.

4. **Step 4: Autonomous Execution**
   * The Antigravity agent reads `specs.md` and runs the implementation code incrementally, checking off tasks in real-time.

---

## 4. Hands-Off Auto Pipeline
To run a feature description automatically without checkpoint approvals:
1. Open the **Create Spec** dialog.
2. Fill out your feature instructions and select **SpecKit Companion**.
3. Click the **Auto** button adjacent to the workflow selector.
4. The pipeline will execute all 4 phases (Specify → Plan → Tasks → Implement) sequentially.
