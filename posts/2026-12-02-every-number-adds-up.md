---
layout: post
title: "Every Number Adds Up: The Business Analyst on My Agent Team"
date: 2026-12-02 09:00:00-0800
description: "Two reports can show different numbers with the same labels and both be right. Why my agent team has a business analyst whose job is making sure every reader knows what each number means."
categories: ["claude-code-loop"]
tags: ["claude-code", "dev-loop", "agents", "glossary", "ba", "method"]
og_image: https://frederick-douglas-pearce.github.io/assets/img/every-number-adds-up-og.png
og_card_source: posts/images/every-number-adds-up/og-card.png
featured: false
claude_code_version_verified: v2.1.330
humanizer_pass: v3.0.0
claims_verified: 2026-12-02
---

Two reports reach the same meeting with two different numbers for what sounds like the same thing, and someone asks which one is right. Sometimes both are. Sales reports bookings, finance reports billings, and the board sees recognized revenue. Each is the right number for its purpose. The trouble starts when the labels don't say which is which. We've all been in a meeting that turns into a debate about whose number is wrong, and while it gets sorted out, people trust every number in the report a little less.

My election-data project has its own version. A presidential election has three counts of electoral votes: the electors appointed, the votes cast, and the votes Congress counted. Usually all three match. In 2000, 538 electors were appointed and 537 votes were cast, because one elector from the District of Columbia left her ballot blank in protest. In 1872, three electors voted for Horace Greeley, who had died before the electors met, and Congress didn't count those votes. [An earlier post](https://frederick-douglas-pearce.github.io/blog/2026/it-takes-270-but-270-of-what/) tells those stories. Each count answers a different question, and the data model was built from the start to keep all three counts intact.

A correct data model is only the start. Every reader of the dashboard still has to know which count they're looking at, on every chart, table, and download. Then "is this number right?" answers itself before it slows the reader down. On a business team, that's often the business analyst's job, done through clear labels and accurate documentation. On my agent team, it's the ba, the role I listed in [the first post](https://frederick-douglas-pearce.github.io/blog/2026/a-loop-to-remember/) and ended [the last one](https://frederick-douglas-pearce.github.io/blog/2026/the-developer-in-the-middle/) on. This post is about what the ba agent does, and why I made it a separate agent instead of another instruction for the developer agent that writes the code.

The team works inside my dev loop, the [`dev-loop` plugin for Claude Code](https://github.com/frederick-douglas-pearce/claude-code-loop), which takes a backlog of GitHub issues one at a time: a plan for each issue, then the code, tests, and reviews, with my approval on every plan and every merge.

## A dashboard nobody can ask

The election project includes [a public dashboard](https://explore.us-presidential-election-center.org) with many interconnected pages, each showing a different slice of one shared dataset, and a lot of nuance in what each number means. It's built for non-technical readers to answer their own questions about US presidential elections and to download the data for their own work. (There's also a public API for technical users.) This is self-serve analytics with no one on call to explain a column header. If a table labels a column one thing, a chart axis says another, and the CSV says a third, a reader may decide the site isn't a reliable reference for their project and look elsewhere.

I've seen this before. In a past role I worked on a large dashboard project for executives. Business analysts enforced very specific language that the development team had to follow exactly, and a QA team checked every data element for consistency. To a developer that can look pedantic. It isn't. In my experience, people get confused about terminology more easily than you'd think, and when what they see differs from what they expect, they lose confidence in the data and the analysis.

None of this is specific to elections. Election results happen to be familiar enough for most people to follow the examples. Any dashboard, report, or spec that non-technical people read on their own has the same constraints: one name for each data element on every page, and wording that says plainly and definitively what the number is. If two teams define a term slightly differently, that's two terms, and each needs its own name.

## Three counts, three names

The project's glossary has an entry for each count, and each one says plainly what it is:

- **Appointed electors:** "How many electors a state was entitled to choose in an election, which is its number of electoral votes (its allotment)."
- **Electoral votes cast:** "The electoral votes that electors actually cast for a candidate."
- **Electoral votes counted:** "Of the electoral votes cast, the ones Congress counted in its final tally."

Each entry's "Not" line names a count it must never be confused with, and the glossary orders the three as appointed ≥ cast ≥ counted. Each count has its own job. Electors appointed is the base for a majority: 270 is a majority of the 538 appointed, however many vote. Counted votes decide each candidate's rank and share. Cast votes record what the electors did.

A wording rule backs this up: "counted" is reserved for vote counts. Anything else that gets tallied, such as the states in a national total, gets other wording ("each state included once," not "counted once"). So wherever "counted" appears on the dashboard, it means a count of votes. That was my decision. Keeping it true on every page is the ba's job.

That's a lot of places. The glossary's "Appointed electors" entry lists where the wording ships: the hover lines, captions, chart keys, and axis titles of five charts, several tables, and summary figures on two kinds of pages. Every one is a chance for a developer, human or agent, to write "electoral votes" or "total electors" instead. Each looks reasonable alone, and none says which count the reader is looking at.

The list of elections goes one step further and gives the gap its own column, "Electors without a counted vote." It reads 1 for 2000 and 17 for 1872, which covers Greeley's 3 and 14 more from Arkansas and Louisiana that Congress also didn't count. A reader who finds two different totals for the same year doesn't have to wonder which one is wrong. The page says how far apart they are.

## Why it isn't a job for the developer

Could I put the glossary in the developer's instructions and tell it to follow it? I could. I don't, for two reasons. The first is attention. I clear the context at the start of every iteration, so each Claude instance builds from the written artifacts alone. The election project's glossary has 93 entries (and growing), and any one change touches only some of them. If the developer had to read all of it and check every label against it, some of its attention would go there, away from the code, the tests, and the documentation. Instead, the ba reads the whole glossary, pulls out the terms the plan touches, and hands the developer a short table of the wording to use. That keeps the developer focused on building and testing.

Anthropic's guidance backs that concern. Its [Claude Code best practices](https://code.claude.com/docs/en/best-practices) say every line of a project's standing instructions "takes a little of Claude's attention on _every_ task, whether it's relevant or not." Its guide to [building effective agents](https://www.anthropic.com/engineering/building-effective-agents) adds that for "complex tasks with multiple considerations, LLMs generally perform better when each consideration is handled by a separate LLM call, allowing focused attention on each specific aspect." The ba is that separate call for vocabulary, so each agent keeps its focus.

The second is review. The same best-practices page says handing the _same_ task to a subagent "doesn't make the answer any better," but a reviewer that hasn't seen how the code was written does help. The ba isn't redoing the developer's task. In code review, it checks the wording that shipped against its own spec and the glossary, from a context that never saw the developer's reasoning. I haven't measured whether the ba changes the quality of the code. The claim is narrower: a role that does nothing but vocabulary can check vocabulary every time, so the developer doesn't have to.

## What the ba does

The ba's agent definition puts it in charge of the project's vocabulary: what each term means, and how it reads to someone who isn't an engineer. It produces four things.

- **Glossary entries.** For each term: a plain definition, a precise one, where it's shown, and the source that settles what it means, such as a code constant, an API model, or a recorded decision. A definition is a claim, so when no source settles a meaning, the ba marks the entry as proposed and names the decision I have to make instead of inventing one.
- **Label specs.** When a change adds or edits text that readers see, such as a column header, a chart caption, help text, or the message shown when there's no data, the ba gives the exact wording for each one, the glossary term it uses, and why.
- **Plain-language reviews.** For a draft such as a README or a blog post, the ba quotes each passage a reader could misread, says what's wrong with it, and suggests a rewrite. It checks meaning and plain wording only. Voice belongs to the marketer and to me.
- **Translations.** A technical concept explained for a named audience, such as an executive, ending with what that reader can do with it.

The ba returns specs and findings, and the developer applies them. The ba doesn't edit code. Each [glossary](https://github.com/frederick-douglas-pearce/us-presidential-vote-analysis/blob/main/docs/glossary.md) entry points to the code that ships its wording instead of copying it, so the glossary is less likely to drift out of step with the site.

The ba also writes one sentence on every plan saying who benefits and what they can now do. For one plan, it read: "A reader of a state's history page can now read the state's electors appointed and its total popular vote for each election side by side in one table, under the two charts, and take both away in one download."

That sentence is for an executive who wants the point of an iteration without reading the diff. It's also for me. With coding agents, developers end up working on problems outside their core strengths, and a plain statement of what a change delivers helps me follow what's being built. It was also part of why I built the ba. A private security-testing project of mine was often described with obscure technical jargon at the plan gate, and I needed to understand the value each loop iteration would deliver so I could guide it better.

## What it catches

**A new figure's name.** The "Electors without a counted vote" column started as an API field the issue proposed calling `electors_not_counted`. The ba renamed it `electors_without_a_counted_vote`, for two reasons. The data already had a "not counted" status with a narrower meaning: votes cast that Congress decided not to count. The new figure also includes votes never cast, and votes Congress never reached a decision on. And under the project's own rule, electors are appointed and votes are counted ([#570](https://github.com/frederick-douglas-pearce/us-presidential-vote-analysis/issues/570)). It's a public field name, so the time to get it right is before anyone builds on it.

**Turnout.** One chart shows the total popular vote in each election, and "turnout" is the word that comes to mind. The ba's spec for it said: "Say 'total popular vote', not 'turnout'." Turnout is a share of eligible voters, and this dataset has no eligible-voter figure, so the word would promise a number the page can't back. The plan's user story carries the correction in parentheses, and the glossary has it as a row in its "Say instead" table ([issue #436](https://github.com/frederick-douglas-pearce/us-presidential-vote-analysis/issues/436)).

**Raw codes.** The ba's first job on this project was a pilot: build the glossary from the project's sources and review the labels already shipped against it ([#348](https://github.com/frederick-douglas-pearce/us-presidential-vote-analysis/issues/348)). One finding was that party codes such as `REPUBLICAN` were reaching readers as stored. The fix ([#355](https://github.com/frederick-douglas-pearce/us-presidential-vote-analysis/issues/355)) shows ordinary capitalization on the dashboard, while the API and the CSV keep the code.

**Prose.** The ba reads text as well as labels. When I reframed the dev loop's project page for executive readers, the marketer agent drafted it and the ba reviewed the draft. I applied 14 of its 15 findings, partly or in full ([PR #150](https://github.com/frederick-douglas-pearce/frederick-douglas-pearce.github.io/pull/150)).

## What it costs, and where it's wrong

The dev loop calls the ba at the plan step on every iteration, and again in code review, so each iteration pays for those runs in tokens and time. Anthropic's own [subagent post](https://claude.com/blog/subagents-in-claude-code) warns that for a quick fix, "the overhead of delegation outweighs the benefit." To me, a dedicated agent that keeps one source of truth for terms, and writes value statements I can follow, is worth far more than the overhead. I'm not quoting a number for what the ba adds. The cost posts later in this series are where numbers belong.

It also gets things wrong. Every glossary entry is a claim about what a term means, and reviewers have caught some of those claims being false when they checked them against the code. So I treat the glossary as the ba's best current claim about each term, with the code and the review as the check on it.

## What I can show

The vote repo's glossary has [93 entries](https://github.com/frederick-douglas-pearce/us-presidential-vote-analysis/blob/main/docs/glossary.md). The dev loop's journal shows the ba consulted at the plan step on about 100 issues since I wired it into the loop on October 15, and that number continues to grow. About half of them got a wording spec, and the rest got only the value line. Those numbers count work. They don't measure what readers understand, and I have no before-and-after figure for reader confusion. But if feedback comes in, I have a dedicated agent to handle it and make sure the updates stick.

## What the research says

Communication gaps between roles are well documented. In NaPiRE, a survey of 228 companies in 10 countries, 41% of respondents ranked communication flaws between the team and the customer among their five most critical requirements problems, second only to incomplete or hidden requirements at 48% ([Méndez Fernández et al., 2017](https://arxiv.org/abs/1611.10288)). Terminology is a narrower complaint. The same survey listed terminological problems separately, and they didn't make its top ten. So I'm not claiming that vocabulary is the biggest problem teams have.

What it has going for it is the mechanism from Berry and Kamsties that I covered in [the last post](https://frederick-douglas-pearce.github.io/blog/2026/the-developer-in-the-middle/): each side derives an interpretation without noticing that the other's differs. At the level of words, that's one word used two ways, or two counts sharing one name. Finding those is slow. In an experiment with 57 participants working on real sets of user stories, people inspecting by hand found more near-synonyms than people using a tool, and the authors still call identifying terminological ambiguities time consuming, even with tool support ([Dalpiaz et al., 2019](https://webspace.science.uu.nl/~dalpi001/papers/dalp-scha-brin-ayde-luca-19-ist.pdf)). Eric Evans named the goal "ubiquitous language" in his 2003 book _Domain-Driven Design_. I found no study showing that glossaries reduce defects, so what I'm offering is a practice that has worked in my projects, not a proven one.

## Where the config comes in

The ba isn't in the plugin's engine yet, so installing `dev-loop` won't give it to you. I'm evaluating whether it belongs there. Not every project needs a glossary, but the value statements are useful on their own, so I'm leaning toward adding it. For now, each project adds roles like this through its own loop config. Two of mine add the ba: the election-data project ([issue #369](https://github.com/frederick-douglas-pearce/us-presidential-vote-analysis/issues/369)) and the private security-testing project.

## Try this week

You don't need the plugin or a dashboard. Take a spec, a dashboard, or a report your team ships and ask an agent to list every term that's used two ways, every pair of numbers that look like they should match but count different things, and every term a non-technical reader might misread. Read the list yourself. The disagreements it finds are often ones nobody noticed.

Then write a short glossary for the worst offenders. For each term, give a plain definition, what it is not, and the source that settles the meaning, such as a code constant, a decision record, or the person who owns the call. When you can't find a source, mark the entry as undecided and write down who decides.

Then start a separate agent with a fresh context, give it the glossary, and have it check new wording against it before anything ships.

## Next

The first three posts covered the why: how the dev loop is designed and why each role on its team is worth having. Post 4 covers setup, so you can try the loop on your own projects. It opens the one file each project writes to tell the loop which agent fills each seat. That file is how the ba works from outside the engine. After that, the series goes through each gate in detail.

---

_Drafted with Claude Code. The ideas, claims, and any errors are mine._
