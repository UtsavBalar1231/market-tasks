# Privacy

I don't run a server for ChartMunshi and I don't collect anything. There is no tracking and no account.

**What stays on your machine.** Your settings, your own strategies and rules, and past emails are kept in `~/.chartmunshi`. Downloaded prices and documents sit in the folder of each run. If you keep a holdings file, its contents go into your own weekly email and nowhere else.

**What goes out.** The scripts ask NSE, BSE, Screener.in, 5paisa, GitHub (for price history) and niftyindices.com for public pages. Those sites see your IP address and which stocks you looked up, as they would in a browser. If you choose email, your agent sends it through your own Gmail connection, to you.

**Your settings email.** Cloud runs start on an empty machine, so setup offers to mail your settings to yourself. That email holds your settings, including your trading capital if you entered it. It leaves out your holdings.

**Your AI provider.** The agent reads all of this to do its job, so Anthropic's or OpenAI's privacy terms cover that part.

To remove everything, delete `~/.chartmunshi`, the `chartmunshi-runs` folder and the emails.

Questions: open an issue on [GitHub](https://github.com/UtsavBalar1231/chartmunshi/issues), without personal details in it.
