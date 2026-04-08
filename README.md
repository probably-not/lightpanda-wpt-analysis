# LightPanda Web Platform Test Analysis

I've been exploring LightPanda's Browser for a very long time, but I've never really gotten answers as to where it's at with regards to the actual readiness. The main repo says that they are still in beta, but the checklist that they have there that looks as though it's all filled out is not exhaustive (for example, it doesn't show things like WebSockets at the time of writing) and everywhere that I've seen ask about it just points to the WPT page that can be found at https://perf.lightpanda.io/wpt. This page is nice, but also... massively complicated. There's millions of tests and it can't be analyzed by just looking at it.

So, I grabbed the massive JSON file from their CDN (it's like 250MB!!) and had Claude whip up a Python script to analyze it.

So, [Are We LightPanda Yet](./are_we_lightpanda_yet.md)?

## AI Methodology

I mostly used Claude to get this whole thing rolling since I am too lazy to really write a complete analysis and exploration. I started by feeding Claude Code the following prompt:

> This repo contains a file called out.json. It is the result of curl-ing the URL "https://cdn.perf.lightpanda.io/wpt/2026-04-07_06-46_8f1e3941ce6d2ab56acf2e521fd615f058260228.json", which contains the result for the latest run of LightPanda's browser Web Platform Test run, which runs the test suite of the web platform on their browser to see what their browser is compatible with. The file is massive, hundreds of megabytes. DO NOT ATTEMPT TO READ THE ENTIRE FILE INTO YOUR CONTEXT. Take a small sample of the file (first 100 lines), analyze what the structure of it looks like, and write a simple Python script that will read the entire file and give a complete analysis. The analysis should contain the following: gaps between the complete web platform and lightpanda's browser, how much of the web platform is currently passing, critical components that are missing. The script should output to a readable file. I will then run the script myself, validate the results, and let you analyze the analysis and give me insights about it.

Very basic prompt, just telling Claude Code to only read a snippet of the file since it's massive. I don't let Claude Code run scripts (I know that's one of the ways it generally escapes its own rules), so I also told it to output the Python file and that I would run it. I audited the file, and then ran it to create the discovery report, and then told Claude Code to read the analysis file in order to analyze it and give a report about where we're at.

After the first iteration, I pushed Claude Code a bit with the following prompt:

> Did the analysis script provide all of the information that is necessary for a complete analysis of the current state? Were you missing anything that would give more information? Should the script be adjusted and re-run in order to allow a better analysis of the current state and a deeper understanding of the gaps, critical issues, and what is necessary for a modern web app to run properly on LightPanda's browser?

This led it to creating the [`discover_wpt_structure.py`](./discover_wpt_structure.py) file, which create a discovery document for it to truly understand all of the structure of all of the data in the file (this can be seen in [`wpt_discovery.txt`](./wpt_discovery.txt))

I fed that discovery document back into Claude Code and told it to recreate the analysis script, which led to the final version seen in [`analyze_wpt.py`](./analyze_wpt.py), and then ran it to get the results found in [`wpt_analysis.txt`](./wpt_analysis.txt).

Then I fed the analysis document back into Claude Code and had it generate the report.

Pretty simple stuff, I didn't let Claude actually run any code, and I audited the Python scripts on my own. In the end though, I gotta admit that this was a really nice way of doing data exploration. I didn't have to manually think of creating all of the exploration scripts, Claude managed that, and I became a consumer and reviewer.