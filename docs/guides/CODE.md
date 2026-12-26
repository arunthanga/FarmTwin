# FarmTwin code explained in plain language

Start with one question. Why does the south plot get the pump before the north plot? Both plots use the same pump and see the same forecast. South starts with less water. Following those two readings through the software explains the important decisions.

## A first reading of the files

Open engine/examples/predict_sequence.py in a text editor. The extension .py means it contains Python instructions. A name on the left of an equals sign gives a label to the value on its right. A pair of braces groups named values. Square brackets hold an ordered list. A number in quotes is text, which matters when the program expects a measurement.

The example builds a site, a typical zone and a farm. Each plot gets a copy of the typical settings and its own moisture reading. The example builds a pretend weather response. Nothing is downloaded. The final lines ask two functions to prepare and use the forecast.

A function is a named set of steps. The words in parentheses tell it which values to use. A return statement sends the result back. A loop repeats work, such as calculating the balance for every zone. An exception stops work when the input cannot support a calculation.

## Two routes into the same calculation

The demo passes information directly from one function to the next. On Linux, systemd timers start three separate jobs. A timer only starts work. The service file names the program, permissions and files available to it. The program receives an action word such as weather or plan.

The installed jobs run engine/FarmTwin/runtime.py. Its main function sends each action to the matching operation. Weather makes a request and saves a forecast. Plan reads the most recent forecast, combines it with the current farm file and saves advice. Sync copies saved records to the central database. A separate report action translates today’s stored advice into a short list.

The browser demonstration in mvp/index.html is a separate simulation. Its screen does not confirm the Linux jobs ran. Use the installed report and job logs for operational checks.

## How weather becomes a daily record

cloud_weather.py sends coordinates, timezone and requested weather variables to Open-Meteo. fetch performs the network request. normalize turns parallel lists of dates, reference water use, rain and showers into daily entries. Misaligned lists fail the check. The access key stays in the cloud worker environment.

forecast.py defines what a valid forecast must contain. site reads the farm name, coordinates and timezone. validate compares the location, checks the retrieval time and expects consecutive dates beginning today at the farm. The date in India may already be tomorrow by a server’s UTC clock. A timezone tells the program which calendar to use.

station.py is an independent calculator. It can use the farm’s measured weather to check the provider. The station result never silently changes the forecast. fao56.py supplies the pressure and vapour calculations used in this comparison.

## From a probe to millimetres

irrigation.initialize checks time and quality before doing arithmetic. Imagine a metre-wide soil column half a metre deep under each square metre of ground. At field capacity the pores hold 30% water by volume. The south sensor reads 20%. The missing 10 percentage points across 500 mm of depth give a 50 mm deficit.

The wilting point is 10%. The full available range is therefore 100 mm. A threshold fraction of 0.40 gives 40 mm. The north sensor reads 22% so north begins exactly 40 mm below field capacity. A reading of 22 entered instead of 0.22 fails validation.

The code stores three values for each zone. TAW is the usable range, RAW is the threshold and Dr is the current shortage. The local variable states keeps these separate for each zone. The number grows when the field dries and falls when water is added.

## How the crop changes demand

The example uses stages. coefficient finds the number of days since sowing and walks through each duration until it finds the day. On day 15 the coefficient is 0.35. The example weather gives ET₀ of 5 mm, so the crop uses 1.75 mm. No rain is credited. South reaches 51.75 mm and north reaches 41.75 mm.

An optional fao56 object sends this work to crop_day.compute. The single method gradually moves between three coefficients. The dual method also tracks a shallow layer at the soil surface. A dry surface can lose little water while roots still have access to deeper water. A newly wet surface can evaporate rapidly even when roots are under stress.

In dual mode, kr limits evaporation as the surface dries. ks reduces the plant component when the root zone is short of water. The result contains potential_mm and the adjusted etc_mm. Comparing the two helps explain a stressed crop. The adjusted loss enters the balance. The model uses the start-of-day surface reading and carries that estimate forward within the forecast only.

## Why south goes first

predict divides each projected shortage by its threshold. South scores about 1.29 and north about 1.04. A score reaching one makes an active zone eligible. A higher score goes first. An exact tie is resolved by the zone identifier. Fallow zones are excluded.

Each millimetre on 100 m² takes 100 litres. South needs 5,175 litres in the soil. With 80% efficiency the pump must supply 6,468.75 litres. The zone takes 2,400 litres per hour, or 40 per minute. Dividing gives about 161.72 minutes.

The variable cursor tracks the next available start. It begins at minute 1,080, or 18:00. South finishes at about 20:42. North takes about 130.47 minutes and finishes around 22:52. The pump’s maximum 3,000 litres per hour is a limit. The zone flow determines duration.

The balances list follows input order. The sequence list follows pumping order. Read sequence to see what runs first. Within the simulation only water that fits the available time reduces the next deficit. For example, with only one hour available, south gets 2,400 gross litres, which supplies 19.2 mm net. Its projected closing shortage becomes 32.55 mm.

## Where the records go

storage.py maintains a local SQLite file. Think of a table as rows in a register. A forecast row records what the weather worker received. A plan row records selected inputs, forecast identity and the result. A content identifier is derived from the saved information so an identical retry need not add a second row.

A blank synced_at value means the row still needs uploading. sync sends up to 100 records in one PostgreSQL transaction. A transaction makes the whole group succeed or fail together. After PostgreSQL confirms success, SQLite records the acknowledgement. If power fails between those steps, the same identities let PostgreSQL ignore the repeated rows.

The central table is farmtwin_events_v1. The payload column holds structured data called JSONB. The farm name and event time help find earlier records. A farm name filters data and carries no login authority. Restrict database access to authorized staff.

## What else the engine contains

The following files support studies outside the daily scheduling path. Their presence alone does not mean an advisory checked the pipes or the crop yield.

- network.py, components.py, emitters.py and headloss.py describe connections, devices and pressure losses. solver.py works out network flows. transient.py examines rapid changes.
- agronomy.py estimates heat accumulation, growth and yield response. richards.py studies water movement in soil. The practical planner uses a simpler soil store.
- quality.py checks suspicious readings. assimilation.py uses observations to refine estimates. The daily input still needs an explicit quality assessment from the operator or gateway.
- preprocess.py and postprocess.py prepare and present data. evaluate.py and optimize.py support comparisons between designs. commissioning.py supports checks when putting a system into service.

## Check a change without risking a field

Run the example in a private test copy, then change only one value. Reduce end_minute from 1380 to 1140. South should use the available hour and north should receive no time. The reason window_limit explains the difference. Restore the original before testing a different change.

Read engine/tests/test_prediction.py for timing and pump limits, test_fao_guide.py for published calculations and test_storage.py for storage and recovery. A test states what should happen and checks the observed result. Failing an example is a reason to investigate. Passing every example still leaves calibration, operator review and confirmation of actual delivery.
