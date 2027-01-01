# Geospatial indexes

## What it is
A geospatial index finds the rows near a point or inside an area. It works by cutting the map into pieces and giving each piece a name or a place in a tree, so that "near" becomes a lookup of a few pieces. The pieces may be fixed cells, such as geohashes and hexagons, or may follow the data, as in a quadtree or an R-tree [7].

## Why it matters
"Restaurants within 1 km" compares two numbers at once, and an ordinary [index](database-indexes.md) sorts by one. An index on latitude narrows 10 million places to a strip 2 km tall that runs around the whole globe, perhaps 20,000 rows in dense areas, of which 30 are close. An index on both columns does little better, since the second column is sorted only within each exact value of the first. Ride matching adds writes: 2 million drivers who report their position every 4 seconds make 500,000 updates a second, which rules out any index that is expensive to change.

Used in: [uber](../design_docs/uber/) (drivers in map cells, in memory), [yelp](../design_docs/yelp/) (a quadtree that never changes once built, at most 500 businesses in a leaf)

## How it works
**Fixed cells.** Cut the world into a grid, number the cells, and store each item under its cell's number.

1. **Geohash** halves the map again and again, left or right, then bottom or top, and writes one bit each time. Five bits make a letter, so a shared beginning means a shared box. A 5-letter cell is about 5 km wide, and a 6-letter one 1.2 km by 0.6 km.
2. Because the name is a string, a plain B-tree or sorted set holds it, and "everything in this box" is a range scan over a prefix.
3. A search looks up the cells that touch the circle, usually the center's cell and its eight neighbors, and then computes the true distance for each item found.

**Worked example.** A city of 20 km by 20 km has 10,000 drivers spread evenly. A search for those within 1 km should find 79 [1]:

| Cell side | Cells looked up | Drivers read |
|---|---|---|
| 0.25 km | 81 | 127 |
| 0.5 km | 25 | 156 |
| 1 km | 9 | 225 |
| 2 km | 4 | 400 |
| 5 km | 2 | 1,253 |

Small cells read few extra drivers and need many lookups, and large cells the reverse. A cell about as wide as the search radius is the usual balance.

**The edge problem.** Two cafes on either side of a cell border can be 10 m apart and share no prefix at all. A search of only the center's cell misses one of them. Checking the neighbors isn't an optimization. Leaving them out is a bug that shows up only for some users [2].

**Trees that follow the data.** A **quadtree** starts with one square and splits any square that holds more than a limit, say 500 items, into four. Manhattan ends in tiny squares and the ocean stays one big one. An **R-tree** groups nearby items into rectangles, and the rectangles into larger ones, like a [B-tree](database-indexes.md) whose keys are boxes. It can hold shapes as well as points: it first finds rectangles that overlap, then tests the exact shape [3].

## Trade-offs and variants

| Index | Dense and empty areas | Cost of a move | Pick it when |
|---|---|---|---|
| Geohash in a sorted set or B-tree | same cells everywhere, so dense ones overflow | cheap: remove one key, add one | the store has no spatial index, or items move |
| Hexagons (H3) | the same | cheap | analysis and pricing per area: all six neighbors are equally far |
| S2 cells | cells of many sizes can cover one shape | cheap | areas with odd borders, worldwide |
| Quadtree, in memory | adapts | may split or merge squares | places that rarely change, rebuilt as a whole |
| R-tree (PostGIS) | adapts | a tree update on disk | shapes, mixed filters, and data that lives in PostgreSQL anyway |

**Start with the database at hand.** For a million restaurants that change daily, PostgreSQL with PostGIS answers in milliseconds, and filters such as "open now" live in the same query. A separate index earns its keep for moving items or very high read rates.

**Moving items change the problem.** Positions are worthless after seconds and arrive constantly, so they belong in memory with an expiry, and losing them costs one reporting interval. Writing only when the cell changes cuts most of the work: a car at 30 km/h crosses a 1 km cell in 2 minutes, which is 30 reports, 29 of them without an index change.

**Nearest k, without a radius.** Search the center's cells, and widen ring by ring until there are k results. Then go one ring further, because an item in the corner of an inner ring can be farther away than one just across the next border.

**Straight lines mislead.** A driver 300 m away across a river may be 15 minutes off. The index picks candidates, and a routing service ranks the best 20.

At ten times the traffic, the natural shard key is the region, since nobody searches two cities at once. But regions are uneven, and one stadium can overload one cell. Real systems shard by city or by a coarse cell, then split the busiest further.

## In real systems
- **Redis** stores a point as a 52-bit geohash in a sorted set, and `GEOSEARCH` does the cells and distance checks [4].
- **Uber's H3** is a grid of hexagons in 16 sizes. An average cell is 0.74 km² at resolution 8 and 0.11 km² at resolution 9 [5].
- **Google's S2** projects the globe onto a cube and numbers cells along a curve that keeps neighbors close. It has 30 levels below the six faces, down to cells of about 1 cm [6].
- **PostGIS** adds an R-tree index to PostgreSQL. It indexes bounding boxes only, and the exact shape is tested afterwards [3].

## Check your understanding
1. A food app searches within 5 km using cells 1 km wide. Estimate the cells to look up, and say what else could be changed when that is too many.
2. Yelp's index is rebuilt as a whole, and Uber's changes half a million times a second. Explain why each choice would fail in the other system.
3. A user near a cell border reports that a shop across the street is missing, and only for searches from one side. Name the two likeliest faults, and a test that tells them apart.

## My notes
<!-- yours -->

## Sources
1. A simulation run for this note: 2,000 random searches with a 1 km radius, cells on a square grid, all cells touching the search square read. Read 12/31/26.
2. [Geohash](https://en.wikipedia.org/wiki/Geohash), Wikipedia, undated. Read 12/31/26.
3. [Introduction to PostGIS: Spatial Indexing](https://postgis.net/workshops/postgis-intro/indexing.html), PostGIS project, undated. Read 12/31/26.
4. [GEOADD](https://redis.io/docs/latest/commands/geoadd/), Redis, undated. Read 12/31/26.
5. [H3: Tables of Cell Statistics](https://h3geo.org/docs/core-library/restable/), Uber, undated. Read 12/31/26.
6. [S2 Cells](https://s2geometry.io/devguide/s2cell_hierarchy.html), Google, undated. Read 12/31/26.
7. [Database Indexing](https://www.hellointerview.com/learn/system-design/core-concepts/db-indexing), Hello Interview, undated. Read 12/31/26.
