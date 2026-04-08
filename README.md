# LightPanda Web Platform Test Analysis

I've been exploring LightPanda's Browser for a very long time, but I've never really gotten answers as to where it's at with regards to the actual readiness. The main repo says that they are still in beta, but the checklist that they have there that looks as though it's all filled out is not exhaustive (for example, it doesn't show things like WebSockets at the time of writing) and everywhere that I've seen ask about it just points to the WPT page that can be found at https://perf.lightpanda.io/wpt. This page is nice, but also... massively complicated. There's millions of tests and it can't be analyzed by just looking at it.

So, I grabbed the massive JSON file from their CDN (it's like 250MB!!) and had Claude whip up a Python script to analyze it.

So, [Are We LightPanda Yet](./are_we_lightpanda_yet.md)?