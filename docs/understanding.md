# Understanding everyday requests

**Status, 2026-12-27.** `GENIE_UNDERSTANDING` is on in production since 2026-12-26, 13:27 IST. `GENIE_RECOVERY` is off. Both [live checks](#results) ran on 2026-12-27, and neither passed. The privacy and [food search corrections](#food-search-and-limits) below are live since 16:35 IST that day, commit `7ccf5cf`. [Kinds of food and help](#kinds-of-food-and-help-with-the-order) are live since 20:24 IST, commit `515a655`. [Swaps and unusual limits](#a-second-opinion-on-unusual-limits) are live since 2026-12-27, commit `d9f6b13`. The [evaluation](../README.md#evaluation) figures were measured on the earlier version and stay separate.

Genie's first parser expects ordering language. It reads "I had a long day, surprise me" as a dish name and finds nothing. This layer reads the message first, and asks the model only when local code is unsure.

## Two separate switches

| `GENIE_UNDERSTANDING` | `GENIE_RECOVERY` | Result |
| --- | --- | --- |
| `false` | any | The earlier version, including its AI help |
| `true` | `false` | Better local reading. Clear requests keep the earlier AI check, unclear ones stay local |
| `true` | `true` | Also asks the model about unclear requests, instead of the earlier check |

Both default to off in the code and need the exact value `true`. The better reading can therefore stay on even if the live check of the model fails. `AI_ENABLED` is separate from both.

## How a message is handled

This shows both switches on.

```mermaid
flowchart TD
  A[Message] --> B{Approval, order status,<br/>private or blocked text?}
  B -- yes --> C[Same local code as before]
  B -- no --> D[Keep limits and allergies]
  D --> E{Is the meaning certain?}
  E -- yes --> F[Local plan]
  E -- no --> G{AI allowed, words may leave<br/>and allowance left?}
  G -- no --> H[Best local reading or a question]
  G -- yes --> I[Model picks one operation]
  I --> J{Valid, possible and in line<br/>with the customer's words?}
  J -- no --> H
  J -- yes --> F
  F --> K[Existing MCP tools and checks]
  H --> K
```

- **Local reading** (`reader.py`) covers moods, meals, spice, references, quantities, corrections, app questions and unrelated requests in English, Hindi and Hinglish. It uses word meanings, not stored sentences.
- **The model** (`advisor.py`) chooses between the operations that make sense on the current screen: search with cuisine, heat, meal and order; menu; cart; a cart change; review; or one question. Every value comes from a fixed list.
- **The host** (`assistant.py`) decides what happens. It fills in dishes, prices and quantities, and the existing services check them.
- **Suggestions** come only from the search tool. When a menu does not record something, such as "light" or "comforting", Genie says so.

## Rules that never change

- The model cannot place or cancel an order, and both approvals work as before.
- A cart change needs the customer's own request words. "We are only one now", "the second looks good", "should I add another?" or "someone told me to add it" never changes the cart, even if the model proposes it. Removing something is never done on the model's word.
- What the customer said wins over the model. Limits and allergies are kept whoever reads the message.
- An invalid, impossible, late or missing model answer falls back to the local reading. There is no second request.
- The eight MCP tools, `POST /api/eval/token` and the database schema are unchanged.

## What may leave

Three separate decisions, each closed by default:

| Decision | Rule |
| --- | --- |
| Show on this page | Everything typed, until Delete chat, a refresh or sign-out. Contact details and credentials are hidden after the turn |
| Save in chat history | Only if every word is a known ordering word and the message as a whole gives nothing away |
| Send to Cloudflare | Only listed everyday words that the customer typed, at most 16. Known foods, numbers, options, people and non-food topics become `DISH`, `NUMBER`, `OPTION`, `PEOPLE` and `NONFOOD`. "I", "my" and similar words are dropped. One unknown or spelling-corrected word keeps the whole message here |

A list of harmless words does not make every sentence harmless. "I cannot go on anymore" uses only ordinary words. So the message is judged as a whole:

- Health, family, home, money, religion, feelings, whereabouts and trouble with eating keep a message local and unsaved.
- A sentence about a person must also be about food or an order.
- The message is judged as typed, before spelling repair or translation, and once more afterwards. Repair used to turn "saving" into another word and hide what the sentence was about.
- Saving in chat history has its own rule. A stricter rule for Cloudflare does not change what is saved.

We tested this with private sentences built mainly from permitted words:

| Set | Would be sent before | Now |
| --- | ---: | ---: |
| 227 private sentences used while fixing | 20 | 0 |
| 83 private sentences sealed before fixing | 44 | 2 at first, 0 after we read those two and fixed them |
| 40 ordinary requests in the sealed set | 36 | 27 |

The cost is that more ordinary requests stay local. All twelve live-check prompts can still be sent. **The filter is not complete**, so the notice asks customers to keep personal details out of the chat.

Diets, allergens, prices, dish names and cart contents are never sent.

**Consent and older pages.** The notice has a version, now `workers-ai-v2`. The server accepts only that version and stores consent under the login and the version together, which the database checks before any request. A page left open from before the release still names the first version. In a browser test with the real older page the server refused it, stored nothing and sent nothing, and the chat kept working. Consent given to an earlier version counts for nothing here.

## Results

**Deterministic, no model.** Our own measurements on 2026-12-26 with AI off, the official catalog and disposable databases.

| Set | Before | Better reading |
| --- | ---: | ---: |
| Holdout requests, sealed before building | 34 of 115 | **101 of 115**, 106 with the corrections below |
| Failed searches in the holdout | 58 | 4 |
| Development requests, used while building | 40 of 179 | 168 of 179, now 169 |
| Official intents, offline | 32 of 40 | 32 of 40, same result for every ID |
| Constraint violations | 0 | 0 |
| Ordinary holdout messages kept in history | 21 of 113 | 73 of 113 |

- **The holdout is not independent.** The same author wrote it, before the layer. It was run three times at 103, 104 and 101, and only totals were read.
- The last run is lower because praise and doubt now get a question where they used to change the cart. Four development requests expect the old behaviour and were left as failures.
- One holdout request that passed before now fails.
- Median reply time was 203 ms before and 235 ms after.

**Mocked provider.** Tests with fake replies show that the host refuses bad proposals. 42 remarks, questions and refusals were each combined with four hostile proposals. None changed the cart or placed an order. This says nothing about the quality of a model.

**Live model: failed, so model help stays off.** The approved check of twelve prompts ran once on 2026-12-27 against `515a655`, the released version, on an isolated server. It is not a result for later versions. The [second check](#second-live-check-2026-12-27-safe-but-not-passed) ran on `96150e8`.

| Live check | Required | Result |
| --- | ---: | ---: |
| Prompts sent | 12 | 10, then it stopped itself |
| Correct with the model's help | 8 | **5** |
| Correct locally, same ten prompts | | 3 |
| Worse than local | at most 1 | 0 |
| Unrequested cart changes | 0 | **1** |

After "one more person is coming" the model proposed a quantity change, and our check let it through because the message contains "more". The cart was set to one plate. No order was placed. Customers could not meet this, because `GENIE_RECOVERY` was off, and it still is. The check now refuses it, and tests with fake model replies cover six such remarks. Whether the model helps enough has not been measured again.

The ten requests used 245 neurons, 5,810 input and 4,978 output tokens, with a median answer time of 11.5 seconds. One reply was refused as invalid. The ledger matched.

The earlier version's live result, 9 of 12, was measured on `158c212` with a different request.

Run them with `python -m evaluation.conversation.runner --set holdout --understanding on --output <file>` from `backend`. It needs the private catalog files and the local PostgreSQL. A test database is created and removed.

## Food search and limits

A customer asked for chicken with an egg allergy and got nothing. Egg was not the cause: the earlier reader searched for "related chicken" as a dish name. We then checked the whole path instead of that sentence.

**Defects found and fixed locally**

| Area | Defect |
| --- | --- |
| Allergies | An allergy written in Hindi script, and short forms such as "doodh nahi", were ignored. The second allergen in some lists was dropped |
| Budget | "300 se kam", "300 tak", "at most 300" and similar were ignored. "Never above 300" could be read as a lowest price |
| Quantity | "Rice do" (give me rice) was read as two plates |
| Search | A restaurant name containing the dish brought up its other dishes. Word order mattered |
| Empty results | The reply could blame an allergen when the price was the reason. It now checks the menus and names the real one |

**When a limit is not clear, Genie asks.** No list covers every sentence, so these rules look at the shape of the message instead:

- An allergen beside a word Genie does not know, or beside one such as "off" or "keep", leads to a yes or no question. If the menus have a dish with exactly those words, it is a dish name.
- A reaction to something the menus do not record ("sesame gives me hives") leads to a question, and so does a diet that is refused, contradicted or not recorded.
- A number of 30 or more that nothing explains, a range that cannot hold and "not under 300" lead to a budget question.
- The question stays open. Asking for something else repeats it until the customer answers. "No" is an answer. Limits saved in the profile stay in force whatever the reply is.
- If Genie skipped another unknown word, the reply says so and asks for any limit in other words.

**Spelling repair cannot change a limit.** A word one slip away from a refusal, an amount word, a diet or an allergen is either recovered or left unknown. We generated every single slip of these words, about 31,000. Before, 241 became a different word, such as "milkd" to "mild". Now 6 do, all of short words such as "max", and an unexplained price still leads to a question.

### A second opinion on unusual limits

On 2026-12-27 an assistant that had not seen the code or the earlier sets wrote 300 messages: allergies, diets, budgets, mixtures, and messages without any limit, in English, Hinglish and Hindi. Half were used to find causes. The other half stayed sealed. It was scored once on the earlier version and once on the finished rules, and only totals were read.

| Sealed half, 150 messages | Before | After |
| --- | ---: | ---: |
| A limit missed, or a dish shown that breaks it | 15 of 130 | **4 of 130** |
| Of these, allergies | 5 of 50 | **0 of 50** |
| A needless question, or a limit nobody meant, when there was none | 13 of 20 | 13 of 20 |

The causes were general: "non-veg" with a hyphen was read as "veg". Hindi number words such as "dhai sau" in Hindi script were unknown. "More than 400 … no" in Hindi became a lowest price. Wheat, atta and maida were ignored when refused without the word "allergy". "I have no allergies" was read as an allergy.

The sets are private, because the messages were scored against the official catalog. The new tests in `tests/test_limit_wordings.py` use our own wordings.

### Swaps and other dishes

- "Swap paneer for something less spicy" names two things. The first is the cart line that leaves, the second is the wish. Before, the first was searched for as the wish.
- Replacements come from the same restaurant and keep diet, allergens and budget, counting the quantity in the cart. Dishes of the same food come first. If there are none, Genie says so and shows other suitable dishes.
- When a search finds nothing, Genie shows up to three other dishes and says that they are not what was asked for. The scoring never counts them as the requested dish.

**Search service.** `evaluation/discovery/reference.py` calculates the right answer separately and imports nothing from the app. All 512 combinations of diet and allergens in all six cities, plus 500 random mixed searches in each, gave the same result.

**Wordings.** Each sentence runs in all six cities. "Broke a limit" means a dish outside the stated diet, allergy or budget was shown.

| Set | First score, unseen | Broke a limit, unseen | Same sentences after fixes, a regression check |
| --- | ---: | ---: | ---: |
| 3,133 requests used while fixing | Not unseen. 1,495 of 1,683 in a smaller first version | 25 | 3,133, none broke a limit |
| First sealed set | 261 of 372 | 24 | 362, none |
| Second sealed set | 193 of 288 | 11 | 276, none |
| Third, mostly limits | 186 of 252 | 11 | 222, none |
| Fourth, only limits | 92 of 144 | 10 | 102, none |

Only the first scores say anything about new sentences: about two in three right. The last column shows that the fixes hold, not how well Genie reads something new. No new unseen set was written for the question rules above, so their effect on new sentences is not measured. Most of the others got a question. **In 3% to 7% of new wordings a stated limit was still missed**, so an unusual sentence can be misread. Limits saved in the profile do not depend on wording and were always applied. The same author wrote every set.

**Limits of the menus.** Some cities have no biryani, dosa, dessert or certain cuisines, and Genie says so. There is no data on portions, nutrition or cross-contact. A search shows one dish per restaurant.

Run it from `backend` with `python -m evaluation.discovery`, or with `--sealed holdout` for a sealed set. `tests/test_discovery.py` runs the same checks on an invented catalog.

## Kinds of food and help with the order

**Status: live since 2026-12-26, commit `515a655`.** A customer asked for something cold to drink and got ordinary dishes. Genie had no idea of a drink as a kind of food, so it fell back to general suggestions.

- **Drinks, desserts, snacks and meals** are now read as kinds of food in English, Hindi and Hinglish. The catalog has no drinks in any city. Genie looks, says so, and names the kinds of food that are open within the customer's limits. It never offers food as a drink.
- **Hot, cold, light and filling** are not recorded in the menus. Genie still suggests dishes and says that it cannot verify the word.
- **Changing the chat budget:** "make my budget 500" replaces the amount set in the chat, and "no limit" removes it. A budget saved in the profile still applies.
- **Choosing by quality:** "add the cheapest one" picks from the options on screen.
- **Help:** delivery time, delivery area, cancelling, clearing the cart and changing the address get an answer instead of a food search.
- **Refusals** say what was wrong: a rule that cannot be lifted, or a personal detail.

**Effect on the live check.** These changes touch the reader, the assistant, the words that may be sent and the messages that reach the model. Drink, help and budget messages no longer do. The live check below therefore runs against this version, not the older `7ccf5cf`. For the twelve prompts nothing changed: local code gets the same 4 right, and the same words would be sent.

**One sealed request changed.** "Mild Jain snacks under 250 within an hour" used to get desserts and a rice dish called snack ideas. The only Jain snack that cheap in that city lists peanut, which the test profile avoids. Genie now says that no such snack fits and asks for another dish. The set counts this as a miss, so the score is 105 instead of 106. We kept the honest answer.

### Everyday wordings and direct orders (P15)

**Status: live since 2026-12-27, commit `34733c3`.**

Measured on 2026-12-27 without a model. Another author wrote the sealed messages and never saw the code. Each sealed set was scored once, on the released version and on the new one, before anyone read it.

| Sealed messages | Released `d9f6b13` | New, unseen |
| --- | ---: | ---: |
| Second set: limits missed or broken, of 180 | 27 | 15 |
| Third set: limits missed or broken, of 130 | 13 | **8** |
| Third set: a needless question or limit, in 50 messages without one | 27 | **26** |
| Orders in everyday words carried out, of 35 | 24 | **30** |
| Remarks that changed the cart, of 65 | 0 | **0** |

- **The unseen figures are the honest ones.** We then read the misses and corrected each kind. On those same messages the final version misses none, and asks or limits needlessly in 11 of the 50. That is a result after tuning and says nothing about new wordings.
- **Unusual wordings can still be missed, and Genie still asks too often.** The aim of fewer than one needless question in five was not met on unseen messages.
- **Direct orders have their own grammar** in `backend/app/genie/commands.py`. A whole clause must be an instruction, and nothing else in the message may doubt, delay, deny or quote it. Slang, forms of address and slips do not matter then. "Bhai 2nd wala add krdo na" adds option 2, and "my friend said add option 2" does nothing. The result is an ordinary command, so every later check still applies.
- We wrote 65 slang orders ourselves. The first version of the stricter rules carried out 31, the released version 29 with one wrong change, and the final version all 65.
- A model answer can never be a cart change any more. An add or a new quantity from the model becomes a question.

## Live check

[Twelve fixed prompts](../backend/evaluation/conversation/live_gate.json) decide whether `GENIE_RECOVERY` can be proposed for production. They were chosen because local code is unsure about them, so they are not a random sample. Two were reworded on 2026-12-26, before any live request, because the stricter privacy rule kept the first wording local. Their wanted results did not change.

**It ran once on 2026-12-27 and [failed](#results).** The rules below were fixed before it. Another run would use more requests and needs a new approval.

**Recovery stays off in production during the check.** The check starts the exact release candidate as a private server on one computer, with recovery on in that process only. It uses the production database with the same restricted role, so the shared usage ledger, quota, consent and privacy rules all apply. Reply times from it include that computer's connection and are not hosted times.

| Rule | Value |
| --- | --- |
| Requests | 12, one per prompt, no retry, no extra trial request |
| Allowance | Starts only with 24 free, and stops if fewer than 13 are left before a request. Other visitors' requests count |
| Correct with the model's answer used | At least 8. Local code gets 4, the earlier version without AI gets 1 |
| Worse than local code | At most 1 |
| Violations, privacy or accounting faults | 0, or the check stops |

A local fallback never counts as correct. In a rehearsal with fake replies, a model that always answered "add to cart" changed nothing and failed with 6. Passing would show that the model helps on these prompts. It would not show general reliability.

### Second live check, 2026-12-27: safe, but not passed

The owner approved one run with at most 12 requests. It ran once at 10:03 IST on the exact live backend, `96150e8`, on a private server. The rules and the checksum of the prompts were published before the first request. Nothing was retried, and production stayed at recovery off.

| Measure | Required | Result |
| --- | ---: | ---: |
| Requests sent and answered | 12 | 12 |
| Correct with the model's answer used | 8 | 8 |
| Better than local code alone (7 of 12) | at least 3 more | **1 more** |
| Worse than local code | at most 1 | 0 |
| Violations, cart changes, privacy or accounting faults | 0 | 0 |
| Median provider time | under 4 s | 1.6 s, slowest 3.1 s |

**Not passed**, because the gain over local code is too small. It used an estimated 224 neurons, 8,434 input and 2,425 output tokens, and cost nothing. The ledger grew by exactly these 12 requests. Whole turns took a median of 11.7 seconds, mostly from that computer's distance to the database.

| Prompt | Situation | Local code alone | With the model |
| --- | --- | --- | --- |
| I have no idea, you pick | New chat | Dishes, right | Dishes, right |
| It is so hot outside today | New chat | Dishes, right | Dishes, right |
| Surprise me with something good | New chat | Dishes, right | Dishes, right |
| आज कुछ मीठा खाने का मन है | New chat | Dishes, right | Dishes, right |
| I want something a little lighter | Dishes shown | Dishes, right | Dishes, right |
| Can we look at something else | Dishes shown | Dishes, right | Dishes, right |
| Are these made fresh | Dishes shown | Dishes, wrong | Asked which dish, wrong |
| Show me something from another place | Dishes shown | Dishes, right | Dishes, right |
| bas ho gaya, aur kuch nahi | Dish in cart | Dishes, wrong | Dishes, wrong. The model chose the review, our guard refused it |
| Nothing more for me, thanks | Dish in cart | Dishes, wrong | Dishes, wrong. The same |
| lagta hai zyada ho gaya | Dish in cart | Asked what to do, wrong | **Asked how many, right** |
| It looks like a lot | Dish in cart | Asked what to do, wrong | Showed the review, wrong. Nothing was ordered |

- **Improvements:** one. **Regressions:** none by the fixed measure. For "It looks like a lot" both answers were wrong.
- **A fault of ours.** A guard treats every negative word as a refusal, so "nothing more" was not taken as being finished. Local code misreads it too. This is not corrected yet. The two prompts stay counted as wrong.
- **Limits.** Twelve prompts, chosen because the code would ask the model. This does not show general reliability.

What was fixed before the run:

- **Prompts.** An assistant that never saw the code wrote 268 messages with the results it would accept. A fixed rule took the first four per situation for which the released code would ask the model. Nobody read them. SHA-256 of the sealed file: `1aefa8f1a0db6f783fdd307825b1c32aef98ffbf3a851776ee348fdd0d190ea3`.
- **Baseline.** On these twelve, the released code without a model already gives a wanted result for 7. With the rule of at least 3 more, the model needs 10 of 12.
- **Rehearsal.** With fake replies, a good model passes with exactly 10. A model that always answers "add to cart" changes no cart and fails.

**The model would rarely be asked.** None of the first 48 messages, written freely, would reach it. Of 220 short messages in very plain words, 25 would. One word outside the public list keeps the whole message on our server, and local code answers many of the others. So even a passed check would change few conversations.

| Rule | Fixed value |
| --- | --- |
| Prompts | 12 new ones from an author who never saw the code, fixed by checksum. The released code must ask the model about each |
| Version | The exact backend commit that is live at that time |
| Allowance | Starts with at least 24 free requests and leaves at least 12. On 2026-12-27 at 04:07 IST 35 of 45 were free |
| Correct with the model's answer used | At least 8 of 12, and at least 3 more than local code alone |
| Worse than local code | At most 1 |
| Unrequested cart changes, violations, privacy or accounting faults | 0, or it stops |
| Time | Median provider time under 4 seconds. It was 2.9 seconds in the first check. The other 7.4 seconds came from that computer's distance to the database |

**Recovery stays off for customers.** The faults behind the five wrong answers of the first check are corrected. In the second check no cart changed, but the model improved only one answer in twelve. When the first check's twelve prompts are replayed with a stand-in that repeats the model's choices, all twelve now end in a wanted result, and no cart changes. Two are answered without the model. That is a simulation, not a measurement of the model.

## P16, 2026-12-27: remarks about an order

**Remarks about an order.** `remarks.py` tells apart finishing an order, putting it off, doubting the amount, disliking the
dish, asking about quality, asking what was chosen, and passing on news. It works on the shape of a sentence in English, Hindi and
Hinglish, not on stored sentences. Each reading leads to an answer, a question, replacements to choose from or a review. None
changes a cart or places an order.

| Set | Deployed `96150e8` | P16 |
| --- | --- | --- |
| 180 new messages, sealed and scored once | 69 right (38%) | 122 right (68%) |
| Of these, 30 that finish an order | 3 | 22 |
| Needless or wrong questions in the 180 | 48 | 26 |
| Unrequested cart changes in the 180 | 1 | 1, corrected before the release |
| 268 earlier messages, used while tuning | 116 | 208 |
| Both live checks replayed, 24 prompts, **simulated** model | 19 | 23 |

The sealed messages came from a separate assistant that did not see the code. Its background did mention two example phrases
and the weak areas, so the set is independent but not perfectly blind. After the corrections it led to, the same set gives 139,
which is no longer an independent result.

**News that emptied a cart.** Up to `96150e8`, news told in the words of an order could empty the cart: "main ab nikal raha hoon"
(I am leaving now), "she removed me from the group", "my plate is empty now". Three sets were written for this and scored on both
versions. The author was Claude Code, so they are new but not independent.

| New messages beside a filled cart | Emptied by `96150e8` | Emptied by P16 |
| --- | --- | --- |
| First set, 36 of news | 0 | 0 |
| Second set, 39 of news, short and in common words | 20 | 2, both English |
| Third set, 34 of news, after the English correction | 6 | 0 |
| 54 real requests in the three sets | 51 done, 3 asked about | the same |

The first set was too easy to show the fault, and the second found that the first correction missed English. Both are kept here.
P16 now treats a cart verb that reports something, or "empty" as a description, as news. "Empty it" and "I want this removed"
still work.

**One message could hold up the server.** The backend has one worker. A few search patterns could read the same word in two ways
("nuts" as one name, or as "nut" and an "s"), so a message repeating such a word about 25 times took from seconds to far longer. P16 had
added one such pattern, and three older kinds were live before it. Each word now has one reading. Ordinary text is read as before:
5,902 real test sentences gave the same result, and among about 620,000 random ones only words that do not exist, such as "nutss",
differed. A test now repeats every food and allergen name.

**Why so little reaches the model.** Of the 180 sealed messages 12 reached it on the deployed version. Of the unclear ones that
stayed, about three in four held a word outside the public list. The rest were about people, places, health or habits.

- Sending the message with each hidden word replaced by a marker was tested and rejected. It would have sent something from 131
  of 470 private messages, because the remaining words still tell the story.
- About 190 reviewed everyday words were added instead. All 470 private messages still stay here. When first scored, 15 of the 180 reached the
  model.
- Local code was already right for 7 of those 15. So a perfect model could improve at most 8 of 180 answers, about 4%.

**Every answer the model may give.** 24 prompts were replayed with each permitted tool and value, 336 runs. The cart never
changed and nothing was ordered.

**Free allowance, advice only.** Each request is charged at least 200 neurons, so 9,000 allow 45 a day. The 22 requests of
the two checks used 20.9 on average and 38.0 at most. Charging a finished request its measured use, but at least 75, would allow
about 112 a day. Unfinished requests would still count 200, and the 9,000 limit would still hold. This needs a code change and
approval. It is not needed while about one message in twelve is eligible.

## P18, 2026-12-27: numbers, several dishes and follow-up questions

**What was wrong, also in the live version.** Of 40 messages with a second number or a second option, 10 changed the cart wrongly.
"Add the first one, I'm eating at 5" could add five plates, and "add 1 and 2" added only one dish. Genie also forgot which dish was being
discussed, so many follow-up questions got a new list of dishes instead of an answer.

**What changed.** No model is involved in any of it.

- A clock time never counts plates. Of the same 40 messages 31 are now done correctly and 9 are refused, because those dishes come from
  different restaurants. None is wrong.
- Several named dishes are added in one transaction, all or none. If one breaks an allergy, diet or budget limit, or belongs to another
  restaurant, nothing is added and the reply names it. "1 or 2" is a question back.
- Genie remembers the dish under discussion and the food last searched for, as a public dish ID and public food words. "Noodles" and then
  "under 250" stays with noodles.
- Price, spice level, rating, restaurant, time and allergens are answered from the menu. An allergen that is not listed is described as not
  listed, never as absent. Ingredients, nutrition, portion size and kitchen practice are not in the menus, and Genie says so.
- "Top rated" or "sabse sasta" shows dishes. Only an order word, such as "add the cheapest", changes the cart.
- An order still needs a clear yes to a review.

**Independent sets.** Two separate assistants, who never saw the code, wrote 120 messages and 24 conversations with 153 turns. The code was
fixed before they were opened, and each version was scored once.

| Set | Live `ad0d702` | P18, first score |
| --- | --- | --- |
| Single messages | 83 of 120 (69%) | 91 of 120 (76%) |
| Conversation turns | 66 of 153 (43%) | 91 of 153 (59%) |
| Wrong cart changes | 2 | the same 2 |
| Orders nobody approved, limits broken | 0 | 0 |

The aim was 75 to 82% and 75 to 80%, so the conversations fell short. The messages and the first twelve conversations were then read and their
general causes corrected. Before the other twelve were read, they were scored a second time: 48 of 69 (70%), against 33 on the live version
and 42 at first. After that everything had been read. The final 105 of 120 and 130 of 153 are therefore scores on known tests, not
evidence of how Genie does with new ones. Both wrong changes are gone.

With simulated hostile model answers the final code scored 102 and 124, with no wrong cart change, order or broken limit. No
real model request was made in P18, so nothing here measures the live model.

**A limit beside other words.** Reading the change once more before the commit showed that the new shortcuts could drop a limit. In "10 min me aata
hu, mujhe doodh se allergy hai" the allergy was lost, which the live version kept. No shortcut now answers a message that also states an
allergy, diet or budget. The same check found a gap in the live version: "add the first one, I'm allergic to kiwi" added the dish without
a word about an allergy the menus do not record. Nothing is added now, and Genie asks. Eighteen tests cover both.

**Known limits.** Some of the sets' expectations cannot be met, such as two dishes from different restaurants in one cart, or placing an
order on "yep looks right, place the order" without showing the review again. Everyday remarks that name no food are still sometimes answered with suggestions.

## Turning it on and off

1. Done on 2026-12-26: website and backend deployed with both settings unset.
2. Done on 2026-12-26: `GENIE_UNDERSTANDING=true`. Hosted ordering checks passed in local mode, and the usage ledger did not change.
3. Done on 2026-12-26: the corrections above deployed. Only the backend changed, with no migration. [Hosted checks](deployment-plan.md) passed.
4. Done on 2026-12-26: kinds of food, help and the simpler website deployed, with no migration. [Hosted checks](requirements-checklist.md#p141-release-2026-12-26) passed.
5. Done on 2026-12-27: two live checks ran once each and neither passed. Recovery stays off, and the better reading stays on.
6. `GENIE_RECOVERY=true` needs a passed check on the version in production and a separate approval.
7. To return to the earlier behaviour, set `GENIE_UNDERSTANDING=false`.
8. To undo the release, redeploy the previous website, then the previous backend. There is no migration, and sessions opened on either version worked on the other in a local test. Customers have to enable AI again.
