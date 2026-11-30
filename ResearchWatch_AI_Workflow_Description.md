# ResearchWatch AI -- Workflow Description

## 1. Purpose

ResearchWatch AI provides an autonomous workflow for discovering
research papers and presenting the collected information in an organized
way. This document describes the user-facing workflow demonstrated in
the application.

## 2. Workflow at a Glance

The research process follows these main stages:

1.  The user signs in to the application.
2.  The user opens Discover Papers.
3.  The user enters a research topic and relevant keywords.
4.  The user configures the available search options.
5.  The user starts the autonomous research workflow.
6.  The application processes the request and discovers relevant
    research papers.
7.  The discovered papers are displayed in the Research Library.
8.  The collected information is organized into Research Briefings.
9.  The user can review previous executions through Run History and
    Audit Traces.

## 3. Stage Details

### Stage 1 -- Research Request

The user provides a topic and keywords in the Discover Papers section.
Search options can be configured before starting the workflow.

**Input:** Research topic, keywords, and selected search options.

### Stage 2 -- Autonomous Discovery

After the user starts the workflow, the application processes the
research request and discovers relevant research papers.

**Outcome:** Research papers discovered for the submitted request.

### Stage 3 -- Research Library

The discovered papers become available in the Research Library. Users
can search for papers, read summaries, mark papers as read, and save
papers to favorites.

**Outcome:** A library where users can review and organize discovered
papers.

### Stage 4 -- Research Briefing

The application organizes collected research information into a
briefing. The briefing highlights common themes, key differences, and
useful research insights. Research results can also be exported in
supported formats.

**Outcome:** An organized view of the collected research findings.

### Stage 5 -- Execution Review

Run History allows users to review previous workflow executions,
including their status, duration, and discovered papers. Audit Traces
provide visibility into the different stages of a workflow.

**Outcome:** A record that helps users review workflow activity.

## 4. Safety and Execution Control

The application includes execution limits and an Emergency Stop.

-   When Emergency Stop is activated, new workflow executions are
    blocked.
-   After Emergency Stop is reset, workflow executions can run again.

These controls provide a way to manage workflow execution from the
application.

## 5. Workflow Result

At the end of the process, users can review discovered papers, read
summaries, organize favorites, explore research briefings, export
results, and check execution history.

## 6. Related Project Materials

-   **Demo Video:** Visual walkthrough of the application.
-   **Demo Video Transcript:** Text version of the spoken demo
    explanation.
-   **Feature Overview:** Summary of the main application modules.
-   **User Guide:** Steps for navigating and using the application.

------------------------------------------------------------------------

**Project:** ResearchWatch AI\
**Document:** Workflow Description

*This document describes the user-visible workflow and does not specify
internal implementation details that are not shown in the project demo.*
