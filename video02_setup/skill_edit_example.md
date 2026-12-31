# Video 2 - Customize the FYERS Skills (no code, just text)

After `npx skills add FyersTech/fyers-skills --all --bypass-audit`, the Skills are plain text files on your computer.

## 1. Find the Skill file
Open this file in your course folder:
```
.agents/skills/fyers-trading/SKILL.md
```
Or ask in chat: "Where are my FYERS Skills installed? Open the fyers-trading SKILL.md"

## 2. Add your own rules
Open the `fyers-trading` SKILL.md and add this at the end:

```markdown
## My preferences
- Always show prices, positions and P&L in a table.
- Default exchange is NSE and default product type is INTRADAY.
- Never place an order for more than 1 share or 1 lot without asking me first.
- Before any order, show the order details and wait for my confirmation.
```

Save the file.

## 3. Test it
Start a new chat and try:
- "Show quotes for SBIN and RELIANCE" (should come back as a table)
- "Buy 5 shares of SBIN" (should ask you first, because of the 1 share rule)
