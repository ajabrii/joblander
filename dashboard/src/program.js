// The dashboard, written in OpenUI Lang against the components in library.jsx.
// No model is involved: the queries call the local server.
export const program = `
root = App([matches, applied, skipped, low, builder, overview, pipeline, setup], note, data.setup)

$action = ""
$ref = null
data = Query("get_data", {}, {stats: {seen: 0, matches: 0, cvs: 0, applied: 0}, scores: {labels: [], counts: []}, setup: false, flow: {sources: []}, auto: {enabled: false, running: false, summary: ""}, matches: [], applied: [], skipped: [], low: [], activity: ""}, 5)
act = Mutation("act", {action: $action, ref: $ref})
note = Notice(act.status == "error" ? "That did not work. " + act.error : act.status == "success" && act.data.message != "Saved." ? act.data.message : data.activity)

matches = Page("matches", "Matches", data.stats.matches, [scanButton], [autoBar, matchList])
scanButton = Button("Scan for offers", Action([@Set($action, "scan"), @Set($ref, null), @Run(act), @Run(data)]), "primary")
autoBar = AutoBar(data.auto, Action([@Set($action, "auto_on"), @Set($ref, null), @Run(act), @Run(data)]), Action([@Set($action, "auto_off"), @Set($ref, null), @Run(act), @Run(data)]))
matchList = List(@Each(data.matches, "m", Offer(m.title, m.company, m.location, m.score, m.reason, m.cv, [
  m.cv == "ready" ? Button("Open CV", @OpenUrl(m.cvUrl), "primary") : Button(m.cv == "writing" ? "Writing CV..." : "Make CV", Action([@Set($action, "cv"), @Set($ref, m.ref), @Run(act), @Run(data)]), "primary"),
  m.cv == "ready" && m.canFill ? Button("Fill application", Action([@Set($action, "fill"), @Set($ref, m.ref), @Run(act)]), "soft") : null,
  Button("View offer", @OpenUrl(m.url), "outline")
], [
  Button("I applied", Action([@Set($action, "applied"), @Set($ref, m.ref), @Run(act), @Run(data)]), "ghost"),
  Button("Skip", Action([@Set($action, "skip"), @Set($ref, m.ref), @Run(act), @Run(data)]), "ghost")
], m.cover, m.warning)), "No matches waiting", "Scan for offers, or lower min_score in config.json.")

applied = Page("applied", "Applied", data.stats.applied, [], [appliedList])
appliedList = List(@Each(data.applied, "a", Offer(a.title, a.company, a.location, a.score, a.reason, a.cv, [
  Button("View offer", @OpenUrl(a.url), "outline"),
  Button("Move back to matches", Action([@Set($action, "restore"), @Set($ref, a.ref), @Run(act), @Run(data)]), "ghost")
])), "Nothing applied yet", "Offers you mark as applied are kept here.")

skipped = Page("skipped", "Skipped", null, [], [skippedList])
skippedList = List(@Each(data.skipped, "s", Offer(s.title, s.company, s.location, s.score, s.reason, s.cv, [
  Button("Bring back", Action([@Set($action, "restore"), @Set($ref, s.ref), @Run(act), @Run(data)]), "outline")
])), "Nothing skipped", "Offers you skip land here, in case you change your mind.")

low = Page("low", "Ruled out", null, [], [lowList])
lowList = List(@Each(data.low, "l", Row(l.score, l.title, l.company, l.reason)), "Nothing ruled out", "Offers scoring under your minimum appear here.")

builder = Page("builder", "My CV", null, [], [CvBuilder()])

setup = Page("setup", "Setup", null, [], [Wizard()])

overview = Page("overview", "Overview", null, [], [tiles, chart])
tiles = Stats([Stat(data.stats.seen, "offers seen"), Stat(data.stats.matches, "matches waiting"), Stat(data.stats.cvs, "CVs ready"), Stat(data.stats.applied, "applied")])
chart = ScoreChart("How the scored offers rated", data.scores.labels, data.scores.counts)

pipeline = Page("pipeline", "Pipeline", null, [scanButton], [canvas])
canvas = Pipeline(data.flow)
`;
