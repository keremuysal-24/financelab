---
title: International Economics: Intuition Notes
date: 2026-12-27
---
The intuitions that matter in real life, and how to apply them to the news, rather than exam mechanics. Part 1 is macro (sections 1–13), part 2 is trade (sections 14–25).

**How to read the diagrams:** black = before, amber = after the change or with trade. Dashed curves are indifference curves: everything on one is equally good, and further out is better. The shapes and the worked examples are illustrative, not data.

## Part 1: International macro

### 1. The four building blocks

| Idea | Equation | Intuition |
|---|---|---|
| Interest parity (UIP) | `R = R* + (Eᵉ − E)/E` | Investors compare returns including expected currency moves. A higher interest rate only attracts money if the currency isn't expected to lose that much value. |
| Money market | `M/P = L(R, Y)` | People hold money for transactions (more when Y is high) and less when holding it is costly (high R). |
| PPP | `E = P/P*` (levels); `%ΔE = π − π*` (changes) | In the long run, currencies reflect price levels. High-inflation countries see their currencies depreciate. |
| Fisher effect | `R = r + πᵉ` | Nominal interest rates rise one for one with expected inflation in the long run. |

**Real exchange rate:** `q = EP*/P`. It measures how cheap your goods are compared with foreign goods. Higher q = your goods are cheaper = competitiveness up.

E is home currency per unit of foreign currency, so E up = your currency is weaker.

![FX market above the money market, sharing the interest rate axis: more real money lowers the interest rate from R1 to R2, which raises the exchange rate from E1 to E2](#asset-market)

The two markets share the interest rate axis, so read from the bottom up: the money market sets R, and R then sets E in the FX market. The vertical "home" line is the home return R; the "foreign" curve is `R* + (Eᵉ − E)/E`. The money market is turned on its side, with more money further down.

More money (M₁ → M₂) lowers R, so the currency weakens until foreign and home returns match again. The other shocks:

- Y up → money demand rises → R up → E falls (stronger currency).
- `R*` up or `Eᵉ` up → the foreign return curve shifts right → E rises (weaker currency).

### 2. Short run vs long run

- **Short run:** prices are sticky. Policy and shocks move output and the real exchange rate. Use the DD-AA model.
- **Long run:** prices are flexible, output is at full employment. Money only moves nominal variables (P, E). Use the monetary approach (the four equations) and, for the real exchange rate, RS-RD.
- **Money is neutral in the long run:** a one-time change in M changes P and E by the same %, leaving q, R and Y unchanged.
- **Nominal shocks** (money) change q only temporarily. **Real shocks** (productivity, tastes, government spending) change q permanently.

### 3. Interest rates and currencies: the sign rule

The most useful rule for reading the news:

- Interest rate rises because the central bank tightens (higher real rate, prices sticky) → currency **appreciates**. Money flows in to earn the higher return.
- Interest rate is high because of high expected inflation → currency **depreciates**. The high rate is just compensation for the currency losing value.

> **Real life:** when one central bank raises rates while another keeps them low, the first currency tends to strengthen against the second (e.g. the yen weakened sharply in 2022–24 while the Bank of Japan kept rates near zero and the Fed hiked). Countries with chronically high inflation have high nominal rates and falling currencies (e.g. Argentina).

Quick checks for news:

- More money printing → currency weakens.
- Faster real growth → more money demand → currency tends to strengthen (nominal).
- Higher expected inflation → currency weakens.
- Higher foreign inflation → your currency appreciates over time (a float insulates you in the long run).

### 4. Exchange rate overshooting

After a permanent change in M, the exchange rate moves more in the short run than in the long run, then partly reverses as prices adjust.

**Why:** UIP. If R falls below `R*`, investors need to expect the currency to appreciate from here on, so it must first fall past its long-run level.

> **Real life:** currencies often jump sharply on central bank surprises and then drift back part of the way.

Time paths after a permanent increase in M at t₀:

![Money supply steps up from M1 to M2 at time t0](#path-m) ![Price level rises gradually from P1 to P2 after t0](#path-p) ![Interest rate drops from R1 to R2 at t0, then climbs back to R1](#path-r) ![Exchange rate jumps from E1 to E2 at t0, then falls back to E3, which is above E1](#path-e)

### 5. Policy under floating vs fixed exchange rates

| | Floating | Fixed (peg) |
|---|---|---|
| Monetary policy | Powerful in the short run (moves E, q, output) | Useless: the CB must use M to defend the peg |
| Temporary fiscal policy | Works, but partly offset by appreciation | Very powerful: CB adds money automatically to stop appreciation |
| Permanent fiscal policy | No output effect: appreciation fully crowds out net exports | Raises output in the short run; in the long run prices rise and output returns to full employment |
| Long-run effect of permanent fiscal expansion | Output unchanged, lower q, worse current account | Same as floating |

**Key intuition:** a permanent shock is fully absorbed by the exchange rate under a float, because expectations adjust immediately. Under a peg, the adjustment has to happen slowly through prices.

Under a **float**:

![Monetary expansion: AA shifts right, output and the exchange rate both rise](#dd-aa-monetary) ![Temporary fiscal expansion: DD shifts right, output rises and the exchange rate falls](#dd-aa-fiscal-temporary) ![Permanent fiscal expansion: DD shifts right and AA shifts down, output is unchanged and the exchange rate falls further](#dd-aa-fiscal-permanent)

The permanent case is the temporary one plus a fall in `Eᵉ`, which moves AA down until output is back at Yᶠ (full employment).

### 6. How a peg works and why pegs break

- Under a peg, the CB stands ready to buy or sell any amount at the fixed rate. M becomes endogenous: it's whatever keeps `R = R*`.
- **CB balance sheet:** buying foreign assets → M up. Selling foreign assets → M down.
- **Bad shock under a peg** (e.g. demand falls): the CB has to contract M just when the economy is weak. Recovery comes only through slow deflation, unless the country devalues.
- **Devaluation:** a quick way to get the real depreciation that deflation would deliver slowly. Raises E → q up → exports and output up → CB buys foreign assets → M up.
- **Drawbacks of devaluation:** lost credibility, imported inflation (dearer imports), higher burden of foreign-currency debt, retaliation, J-curve (trade balance gets worse before better), and pointless if the problem is on the supply side.

![Demand falls under a peg: DD shifts left, the central bank shifts AA left, and output falls at the fixed exchange rate E0](#peg-demand-shock) ![Devaluation: the peg moves from E0 up to E1, AA shifts right, and output rises along DD to full employment](#devaluation)

- **Demand falls:** a float would move to 2, with a weaker currency cushioning the fall. To hold E₀ the CB sells foreign assets, M falls, and the economy ends at 3 with lower output.
- **Devaluation:** raising the peg from E₀ to E₁ moves the economy up along DD to full employment.

**Speculative attacks / capital flight:** if markets expect a devaluation (low reserves, weak economy, past devaluations), they sell the currency. The CB loses reserves and must keep R above `R*`. If reserves run out, it's forced to devalue: a self-fulfilling crisis.

> **Real life:** the UK left the ERM in 1992 after a speculative attack on the pound; Thailand's baht peg collapsed in 1997; the Swiss National Bank dropped its euro floor in 2015. Hong Kong (currency board against the USD) and Denmark (peg to the euro) show that pegs can last when credibility and reserves are strong.

### 7. The policy trilemma

You can only have two of three: a fixed exchange rate, free capital flows, independent monetary policy.

- **Peg + free capital** → `R = R*`: monetary policy is set abroad (eurozone countries, Hong Kong, Denmark).
- **Peg + autonomy** → capital controls (Bretton Woods; China for many years).
- **Float + free capital + autonomy** (US, UK, eurozone as a whole, Japan).

> **Real life:** Bretton Woods collapsed (1971–73) when rising capital mobility made pegs with independent monetary policy impossible to maintain.

### 8. The current account

- CA = exports − imports. Exports depend on foreign income and q. Imports depend on domestic disposable income and q.
- Higher domestic income → more imports → CA worsens. Fiscal expansion always worsens the CA.
- **Balance of payments is double-entry:** importing goods (CA −) is paid for by selling assets abroad (financial account +). A CA deficit means a country is borrowing from, or selling assets to, the rest of the world.
- Under a peg, a large CA surplus can cause imported inflation: the CB buys foreign currency, expanding M.

![DD, AA and the flatter XX curve through one point: current account surplus above XX, deficit below](#dd-aa-xx)

XX shows where the CA is at its target. It is flatter than DD: as Y rises, E needs to rise less to keep the CA on target than to keep the goods market in balance, because part of the extra income is saved.

### 9. The current account as saving minus investment

- **`CA = S − I`.** A country that saves more than it invests at home lends the rest abroad (surplus). One that invests more than it saves borrows from abroad (deficit).
- **Where it comes from:** output is used for `Y = C + I + G + CA`. National saving is what's left after consumption and government spending, `S = Y − C − G`. Put them together and `CA = S − I`. (This ignores income earned abroad.)
- **Split saving into private and government:** `CA = Sᵖ − I − (G − T)`. A bigger government deficit (G − T) lowers the CA, unless private saving rises to offset it. That link is called the **twin deficits**.
- **Same CA, two views:** exports − imports shows *what* is traded. S − I shows *who is borrowing*. Both are always true at once.
- **A deficit isn't automatically bad.** Borrowing to invest can pay for itself; borrowing to consume has to be repaid from future income. Each year's CA adds to or subtracts from the country's net foreign wealth.

**Worked example:** Y = 100, C = 60, G = 20, I = 15. Then S = 100 − 60 − 20 = 20 and CA = 20 − 15 = 5. Check: 60 + 15 + 20 + 5 = 100.

![Saving slopes up and investment slopes down; at a world interest rate above their crossing, saving exceeds investment and the gap is the current account surplus](#saving-investment) ![Government saving falls: the saving curve shifts left and the gap between saving and investment, the current account surplus, shrinks](#saving-falls)

- **Saving, investment and the CA:** a small country takes the world real interest rate r* as given. The gap between S and I at r* is its CA.
- **Government saving falls:** S shifts left, I stays put, and the surplus shrinks from S₁ − I₁ to S₂ − I₁.

> **Real life:**
>
> - The Netherlands has run large surpluses for decades, because companies and pension funds save much more than is invested at home.
> - The US runs persistent deficits: it invests more than it saves, and the rest of the world funds the difference.
> - A tariff often doesn't fix a deficit. If S and I don't change, the CA can't either: the currency appreciates and exports fall along with imports.

**When it misleads:** it's an identity, so it doesn't say what *causes* what. A deficit can come from low saving, strong investment or foreigners eager to lend.

### 10. Internal and external balance (Swan diagram)

Under a peg, a country has two targets (full employment, a sustainable CA) and needs two instruments: fiscal policy and the exchange rate. Using only one usually fixes one target and worsens the other. Inflation pressure = overemployment.

![Swan diagram: II slopes down and XX slopes up, dividing the plane into four zones of employment and current account imbalance](#swan)

II = full employment (internal balance), XX = CA on target (external balance). Only where they cross are both met.

### 11. The real exchange rate in the long run (RS-RD)

- More **supply** of a country's goods (productivity growth) → its goods must get cheaper → real depreciation.
- More **demand** for its goods (tastes, government spending) → real appreciation.
- For the nominal rate, output growth has two opposite effects (real depreciation vs higher money demand), so the result is ambiguous.

![US relative supply shifts right: the real exchange rate q rises, a real depreciation](#rs-rd-supply) ![Relative demand for US goods shifts right: the real exchange rate q falls, a real appreciation](#rs-rd-demand)

### 12. Optimum currency areas (the euro)

- **Gain** from a common currency: less exchange-rate uncertainty, cheaper trade (bigger with more trade integration).
- **Cost:** losing your own exchange rate and monetary policy when hit by an asymmetric shock.
- A currency area works better with high labour mobility, fiscal transfers, flexible wages, similar economies. The US does better than the eurozone on labour mobility and transfers, which is why country-specific crises (e.g. Greece in the 2010s) were so painful.
- **Maastricht criteria:** inflation, long-term interest rates, exchange-rate stability, deficit < 3% of GDP, debt < 60% of GDP. The Stability and Growth Pact enforces fiscal discipline so that governments don't push the ECB toward inflationary financing.

![GG slopes up and LL slopes down: joining a currency area pays off once integration exceeds theta 1](#gg-ll)

GG = gains from joining, LL = loss of economic stability. Joining pays off to the right of θ₁. Bigger asymmetric shocks shift LL up, so more integration is needed.

### 13. Exchange rate regimes in history

Gold standard (1870–1914) → wars and Depression (1914–45) → Bretton Woods (1945–71/73, dollar pegged to gold, others to the dollar, capital controls) → floating rates (1973–).

## Part 2: International trade

### 14. The core idea behind all trade

- Countries trade because they're different: in technology (Ricardian), in fixed resources (specific factors) or in factor endowments (Heckscher-Ohlin).
- What decides trade is **comparative advantage**: being relatively better, meaning a lower opportunity cost. Not being better at everything.
- Trade is an indirect way of producing. A country gets imports more cheaply by making what it's good at and trading for the rest.
- Trade makes countries richer overall, but not everyone in them. Almost every trade debate is about who wins and who loses, not whether the country gains.

### 15. Ricardian model: productivity drives trade and wages

- Even a country that's worse at everything gains from trade, by specializing where its disadvantage is smallest.
- Wages reflect productivity. Low-wage countries aren't "unfair competition"; their wages are low because their productivity is low.
- A low-wage country can only compete in goods where its productivity gap is smallest. A high-wage country keeps the goods where its productivity lead is biggest.

> **Real life:** the "cheap labor will take all our jobs" argument ignores that wages and productivity move together.

![Straight-line PPF with a steeper trade line: production moves to the cheese intercept Q and consumption C lies outside the PPF](#ricardo-ppf) ![Staircase world relative supply crossing relative demand between the two autarky prices](#ricardo-rs-rd)

- **PPF with trade:** the country specializes at an intercept (Q) and consumes outside the PPF along the trade line (C instead of A). Trade lets you consume beyond what you can produce.
- **World RS/RD:** the world price P lies between the two countries' autarky prices (H = Home, F = Foreign). Both countries gain when it does.

![Stepped demand for Home labor crossing a vertical relative labor supply, which sets the relative wage](#ricardo-wage)

**Many goods:** each flat step is one good, at the height of Home's productivity lead in it. Wages reflect productivity, and the relative wage decides which goods each country makes.

### 16. Specific factors model: the short run

- In the short run, machines, land and specialized skills are stuck in their industry. Only general labor moves.
- When an industry's price rises, the factor stuck in that industry wins big. The factor stuck in the shrinking industry loses. Mobile workers end up somewhere in between (ambiguous).
- The stuck factor is the **residual claimant**: it keeps what's left after paying workers. If revenue rises faster than wages, it gains; if wages rise faster than revenue, it loses.

![Wage diagram: the manufactures curve shifts up by the full price rise, but the wage rises from w1 to w2 by less, and labor moves out of food](#specific-factors-wage) ![Bowed-out PPF touching the price line at the production point Q](#specific-factors-ppf)

- **Wage diagram (the key one):** each curve is price × marginal product of labor, for manufactures (M) and food (F). When one good's price rises, its curve shifts up by the full %, but the wage rises by less. The stuck factor in that industry wins, the other stuck factor loses, labor is ambiguous.
- **PPF:** diminishing returns to labor bow it outward. Production is where it's tangent to the price line.

> **Real life:**
>
> - The 1986 oil price drop helped the U.S. but hurt Texas and Louisiana, which were full of oil-specific capital.
> - Specialized workers in export industries get more jobs and higher pay. Those in import-competing industries (e.g. U.S. routine programmers vs. offshoring) lose.
> - Losers are concentrated and organized; winners are spread out. That's why farmers and steelworkers lobby hard and trade policy is often protectionist.

### 17. Heckscher-Ohlin model: the long run

- Countries export what uses their abundant factor: labor-rich countries export labor-intensive goods, capital-rich countries export capital-intensive goods.
- Over time, everything can move between industries, so winners and losers are split by factor, not by industry: the **abundant factor gains** and the **scarce factor loses**.
- Abundance is relative. What counts is a country's factor mix compared with its trading partners, not its absolute size.
- **The chain to remember:** goods prices → w/r → factor mix in each industry → MPL and MPK → who wins and who loses.
- **Magnification:** factor incomes move by more than goods prices. A small price change can mean a big change in who gets what.

![At the same wage-rent ratio, cloth uses less land per worker than food](#factor-intensity) ![SS curve: a higher relative price of cloth goes with a higher wage-rent ratio](#ss-curve)

- **Factor intensity:** at any w/r, the curve further left is the labor-intensive good (here cloth).
- **SS curve:** goods prices drive factor prices. This is the Stolper-Samuelson link in one picture.

![Box diagram: a flat cloth ray from the bottom left meets a steep food ray from the top right at the factor split](#factor-box) ![PPF with trade: production slides from A to Q, consumption moves outside to C, and the dashed triangle shows exports and imports](#trade-triangle)

- **Box diagram:** how factors are split between industries; each ray's slope is an industry's factor ratio (land per worker).
- **PPF with trade:** production slides toward the export good (A → Q), consumption moves outside the PPF (C), and the trade triangle shows exports and imports.

> **Real life:**
>
> - Trade with low-wage countries puts pressure on unskilled workers in rich countries (the scarce factor) and benefits skilled workers and capital owners.
> - That's why blue-collar unions often oppose trade with poorer countries: under H-O, it's rational self-interest, not ignorance.

### 18. Prices vs. endowments: the key distinction

- A **goods price** changes → factor prices change (Stolper-Samuelson): someone's real income rises and someone's falls.
- An **endowment** changes → outputs change, factor prices stay the same (Rybczynski), as long as the country trades at world prices.
- **Factor-price equalization:** trading goods is trading factors indirectly. With free trade and the same technology, wages would equalize across countries without anyone moving.
- In reality they don't equalize (technology gaps, trade barriers, non-traded services, specialization), so endowments still matter for wages.

![Rybczynski: the PPF shifts out mostly toward the labor-intensive good; at the same price, output of that good rises and the other falls](#rybczynski)

**Rybczynski:** parallel price lines (same prices). More labor means more of the labor-intensive good and less of the other.

> **Real life (immigration):**
>
> - If trade fully set wages, immigrants would change what a country produces, not what workers earn.
> - Since that's not fully true, low-skilled immigration can lower low-skilled wages, at least in the short run.
> - Imports of labor-intensive goods and immigration are substitutes: both add low-skilled labor to the economy, one through goods and one through people.

### 19. Terms of trade and world shocks

- **Terms of trade** = price of your exports ÷ price of your imports. Higher is better.
- To analyze any shock, ask: does it change world supply (RS) or world demand (RD)? Then ask whether your export good becomes relatively scarcer (good for you) or more plentiful (bad for you).
- Growth biased toward your own exports worsens your terms of trade. You flood the market with what you sell. In extreme cases a country can grow and end up worse off (immiserizing growth).
- Growth biased toward your imports improves your terms of trade.
- Your trading partners' growth can help or hurt you. It helps if they get better at what you import, and hurts if they get better at what you export.

![World relative supply of your export shifts right: your terms of trade fall from T1 to T2](#tot-supply) ![World relative demand for your export shifts right: your terms of trade rise from T1 to T2](#tot-demand)

RS shifts for supply shocks and growth, RD shifts for taste and demand shocks. This is the one graph for analyzing any news event about trade.

> **Real life:**
>
> - Japan exports manufactures and imports raw materials. Oil disruptions and bad harvests hurt it. Korean car exports hurt it (competition in its export market). Cheaper energy alternatives help it.
> - Oil price falls help oil importers and hurt oil exporters.
> - A large country cutting its import tariffs slightly worsens its own terms of trade.

### 20. Tariffs and quotas

- A **tariff** is a tax on imports. It raises the home price, so home producers make more, consumers buy less and imports shrink from both sides.
- **Small country** (can't move the world price): always loses overall.
- **Large country** (its demand moves the world price): part of the tariff is paid by foreign exporters, who cut their price. That improves its terms of trade, so a small tariff can make it better off, at the expense of its trading partners and only if they don't retaliate.
- A **quota** limits the quantity instead. The price effect is the same, but the revenue (area c) goes to whoever holds the import licenses. If those are foreign firms, the country loses c as well.

![Small-country tariff: the home price rises from the world price to world price plus tariff; areas b and d are deadweight losses and c is tariff revenue](#tariff-small) ![Large-country tariff: the home price rises, the foreign export price falls, and area e is the terms-of-trade gain](#tariff-large)

P_W = world price before the tariff, t = the tariff. In the large country, P_T is the new home price and P_T\* the lower price foreign exporters now get; the gap between them is t. Imports shrink from D₁ − S₁ to D₂ − S₂. Amber areas are losses to the country, the grey area is a gain.

| Who | Small country | Large country |
|---|---|---|
| Consumers | −(a + b + c + d) | −(a + b + c + d) |
| Producers | + a | + a |
| Government revenue | + c | + (c + e) |
| **Country as a whole** | **−(b + d)** | **e − (b + d)** |

- **b** = production loss: goods made at home that could be imported more cheaply.
- **d** = consumption loss: purchases that no longer happen because of the higher price.
- **e** = terms-of-trade gain: the part of the tariff that foreign exporters pay.

**Worked example (small country):** the world price is €10 and the tariff is €2. Home output rises from 40 to 50, consumption falls from 100 to 90.

- Consumers lose 2 × (100 + 90)/2 = €190.
- Producers gain a = 2 × (40 + 50)/2 = €90.
- Revenue is c = 2 × (90 − 50) = €80.
- Net loss = 190 − 90 − 80 = €20, which is b + d = ½ × 2 × 10 + ½ × 2 × 10.

> **Real life:**
>
> - The loss is spread over all consumers, while the gain goes to a few producers. That's the same lobbying logic as in the specific factors model (section 16).
> - Tariffs on inputs hurt the industries that use them: the 2018 US steel tariffs raised costs for American firms that make things out of steel.
> - Trade wars: if both large countries try to win e, each loses its export markets and both can end up worse off. The WTO exists largely to prevent this.

**When it misleads:** the graph assumes competitive markets and counts €1 as equal for everyone. It leaves out retaliation, supply security and whether displaced workers find new jobs.

### 21. Economies of scale: trade between similar countries

- Comparative advantage explains trade between **different** countries. It can't explain why Germany and France sell each other cars. **Economies of scale** can.
- **Internal economies of scale:** average cost falls as a firm gets bigger, because fixed costs are spread over more units: `AC = F/Q + c`.
- The trade-off at home: a small market can have many varieties at high cost, or few varieties at low cost. Trade joins the markets, so you get **more varieties and lower prices** at the same time.
- **Intra-industry trade** = countries exporting and importing the same type of good. **Inter-industry trade** (cloth for food) comes from comparative advantage.
- **Winners and losers:** intra-industry trade shifts less income between factors, so it causes less conflict than trade between very different countries.
- **Not all firms gain:** exporting has its own fixed costs, so only the most productive firms export. They grow, the weakest close, and average productivity rises.
- **External economies of scale:** costs fall as the whole *industry* grows in one place (specialized suppliers, skilled workers, shared knowledge). This creates clusters, and history can decide where they are.

**Worked example:** fixed cost F = €1,000 and c = €10 per unit. At Q = 100, AC = 1,000/100 + 10 = €20. If trade doubles sales to Q = 200, AC = 1,000/200 + 10 = €15.

![PP slopes down and CC slopes up; a larger market lowers CC, so the number of varieties rises from n1 to n2 and the price falls from P1 to P2](#scale-cc-pp)

**How to read it:** PP = more firms means more competition and a lower price. CC = more firms means each sells less, so average cost is higher. Firms enter until price equals average cost. A bigger market lowers CC, moving the industry from 1 to 2. Here n counts all varieties buyers can choose from; each country on its own may end up with fewer firms.

> **Real life:**
>
> - The EU single market: much of the trade inside it is similar goods crossing borders in both directions.
> - Clusters: Silicon Valley for tech, or the chip equipment suppliers around ASML near Eindhoven.

**When it misleads:** the model treats all firms in an industry as identical and ignores the workers of firms that close.

### 22. Gravity model: how much countries trade

`Trade = A × Y_i^a × Y_j^b ÷ D_ij^c`

- Trade ≈ size × size ÷ distance. Big economies trade more (they sell more and buy more), and distance reduces trade.
- "Distance" stands for all trade frictions: transport, communication, culture, trust, borders.
- Trade rises with ports and good geography, a shared language or history, and trade agreements. It falls with borders and being landlocked. Even friendly borders cut trade a lot.
- **The distance puzzle:** despite the internet and cheap shipping, distance matters about as much as it did a century ago. Trust, information and time still depend on proximity.

> **Real life:**
>
> - Why the EU trades mostly with itself.
> - Why the Netherlands (Rotterdam) and Belgium (Antwerp) trade far more than their size suggests.
> - Why your biggest trading partners are usually your neighbors.

### 23. Real-world puzzles and how theory adapts

- **Leontief paradox:** the capital-rich U.S. exported labor-intensive goods. The explanation: skills (human capital) and technology matter, not just machines.
- **Dutch food exports:** the land-scarce Netherlands is a top food exporter, because its farming is capital-, technology- and skill-intensive (greenhouses), not land-intensive.
- **Lesson:** simple models give the logic. Real patterns need skills, technology and more than two factors.

### 24. A checklist for reading economic news about trade

1. What changed: a price, an endowment, technology, tastes or a policy?
2. Short run or long run? Short run means stuck factors win or lose by industry (specific factors). Long run means abundant vs. scarce factors (H-O).
3. Supply or demand shift? Which way does each country's terms of trade move?
4. Who wins and who loses, and are the losers concentrated (likely to lobby)?
5. Overall effect: usually positive for the country, so the real question is redistribution and compensation.

### 25. If you only keep five graphs

1. Specific-factors wage diagram (section 16): short-run winners and losers
2. SS curve (section 17): goods prices drive factor prices
3. PPF with trade triangle (section 17): gains from trade
4. Rybczynski PPF shift (section 18): endowments change outputs, not prices
5. World RS/RD with a shift (section 19): terms of trade and real-world shocks
