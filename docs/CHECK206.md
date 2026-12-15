# 206.1 · 双节点验收记录

2026 年 12 月 15 日。Windows、两个临时 Tomcat 10.1.34、共享 H2 2.2.224、Edge 无头浏览器。独立合成账号和临时数据。WAR 的 SHA-256 为 f8fa8f078e89632f6a2ce779b8c49e048253c86d75df83abaa9f8b28c8861837。

在已打包的工程中设置 CAMPUS_BROWSER 指向浏览器可执行文件，然后运行 python lab/run_spring_checks.py --tomcat <Tomcat目录> --h2 <H2文件>。以下为同一次退出码为 0 的运行按顺序保留的 121 行成功记录，包含细项。模拟相机、虚拟验证器和浏览器服务契约使用测试替身，不能推断真人或生产服务效果。

~~~text
PASS role s001
PASS audit permission s001
PASS role club
PASS audit permission club
PASS role gate
PASS audit permission gate
PASS role admin
PASS audit permission admin
PASS role operations
PASS audit permission operations
PASS role reviewer
PASS audit permission reviewer
PASS public screen anonymous policy
PASS second endpoint recognizes signed session
PASS history retains array and read-source
PASS anonymous private knowledge rejected
PASS anonymous face management rejected
PASS venue follow-up keeps date and role queue
PASS date follow-up keeps changed venue
PASS clear day keeps venue
PASS clear venue retains live queue
PASS single-person team cannot finalize
PASS duplicate join returns same two members
PASS team of two finalizes
PASS advance live answer refused
PASS host can close survey
PASS stale page cannot answer closed survey
PASS rank submission
PASS rank moderation permissions
PASS multi submission
PASS multi moderation permissions
PASS open submission
PASS open moderation permissions
PASS peer cannot read free text
PASS second response from same person
PASS merge preserves source responses
PASS one participant after merging two responses
PASS captain must first disband
PASS member may cancel
PASS refund reopens team with one participant
PASS cannot finalize with former participant
PASS former member loses access
PASS captain can disband reopened team
PASS disband clears membership
PASS concurrent refund commits
PASS cross-node refund wins against finalization
PASS six core venues and four distinct mapped extensions match the directory
PASS every extension has a real map anchor
PASS all flat map pins match projected model coordinates
PASS club cannot extend the venue directory
PASS admin can register an additional venue
PASS other node accepts the newly registered venue
PASS student cannot assign classrooms
PASS host assigns floor and room
PASS other node publishes saved floor and room
PASS stale floor edits refused
PASS clearing classroom removes floor from public snapshot
PASS extension capacity is enforced
PASS atomic schedule saved
PASS other venue cannot claim occupied resources
PASS adjacent resource windows accepted
PASS stale schedule revision rejected
PASS unregistered venue rejected on create
PASS unregistered venue rejected on edit
PASS one physical seat under concurrent cross-node booking
PASS transactional seat release
PASS waitlist promoted after release
PASS admin config replicated to gate
PASS stale rule rejected
PASS student cannot manually check in
PASS manual concurrent retry same receipt
PASS gate and board reconcile after manual
PASS gate cannot correct
PASS admin correction reconciles both nodes
PASS duplicate correction rejected
PASS old correction version cannot undo replacement even with matching timestamp
PASS timed seat held for student
PASS stale ticket cannot release new seat
PASS legacy dashboard and replica header
PASS actuator readiness
PASS plan.docx artifact
PASS review.xlsx artifact
PASS logout propagates
PASS virtual passkey enrollment, passwordless login, replay denial, removal and revoked login
PASS isolated registration, recovery, rotation and new password login
PASS separate register and login forms
PASS authenticated student home
PASS Ctrl+K opens real event drawer
PASS poster and calendar downloads
PASS live question arrives without erasing the draft
PASS student reads reopened team and answers a pre-event survey
PASS timed offer confirmed and cancelled in wallet
PASS wallet shows booked attendance and gate shows authorized windows
PASS dark theme persists across reload
PASS student cannot enter operations route
PASS standalone screen, live connection and map
PASS snapshot failure stays visible on connected socket and clears on real recovery
PASS mobile navigation without body overflow
PASS administrator sees live node metrics and slow API ranking
PASS canvas task saved and restored in a fresh page
PASS deadline, owner search and persisted task history
PASS dragging the canvas task persists the new stage
PASS organizer reports download as Office ZIP packages
PASS replaced preview cannot book through the other node
PASS simultaneous confirmations return one ticket and browser retries after missing receipt
PASS student assistant preview, dismiss, confirm, reload and second-node count
PASS failed knowledge index -> retry original -> ready, correct version and scope (browser contract)
PASS RAG stream, citation details and knowledge graph (service contract fixture)
PASS camera consent, JPEG capture, track release and deletion (synthetic camera contract)
PASS node B assigns and clears classroom, node A receives both WebSocket frames and updates its floor view
PASS publisher uploads and replaces a real event cover in draft
PASS workspace refresh rechecks current event and resolves follow-up without storing the transcript
PASS notification links to rejected application and peer sees read without acknowledgement
PASS authorized admin opens check-in rules and correction lookup after publishing
PASS return from review updates phase and clearing focus survives refresh
PASS mismatched identity and expired workspace focus are discarded
PASS browser changes venue, switches date and independently clears both filters
PASS role assistant review, drill-down, rejection feedback, gate window and prohibited action
PASS club draft -> submit -> admin rejection -> club amendment -> resubmit -> publish -> gate and second-node snapshot
PASS event revision changed on peer blocks pending student confirmation
PASS last seat taken after preview leaves no waitlist ticket
~~~
