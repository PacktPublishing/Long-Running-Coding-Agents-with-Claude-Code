from pathlib import Path
import json,hashlib,subprocess,plistlib,shutil
R=Path(__file__).resolve().parent;O=R/'chapter14-17-review-v1'
v=plistlib.loads(subprocess.check_output(['diskutil','info','-plist','/Volumes/SANDISK SSD']));assert v['VolumeUUID']=='1FEBB697-0FEB-41EB-9F15-5B9808B316D3' and v['MountPoint']=='/Volumes/SANDISK SSD'
changes={14:[
('Some code must decide whether the proposal is authorized, which bytes the checks examined, and what the caller should do if the conversation stops halfway through.','The controller must decide whether the proposal is authorized, which bytes the checks examined, and what the caller should do if the conversation stops halfway through.'),
('The SDK earns its place when a caller needs an application contract instead of a terminal transcript.','Use the SDK when the caller needs structured outcomes and action-bound approval rather than a terminal transcript.'),
('The cost of this design is visible. There is an SDK dependency and a strict event consumer to maintain. The benefit is equally concrete: a test can supply a forged success report and establish that no verifier receipt or file replacement follows.','The application must maintain the SDK dependency and strict event consumer. In return, a test can supply a forged success report and establish that no verifier receipt or file replacement follows.'),
('The optional SDK dependency must be available in the interpreter running these examples. Otherwise, pytest skips the SDK test module rather than testing the controller.','The optional SDK dependency must be available in the interpreter running these examples. Otherwise, pytest skips the SDK test module rather than testing the controller. With uv, run `uv sync --frozen`, then prefix each Python command below with `uv run --frozen --with claude-agent-sdk==0.2.163`. Keep that prefix for the Chapter 15 and 16 commands as well. A skipped module does not establish that its boundary works.')],
15:[
('A schedule describes when work becomes eligible. Admission decides whether eligible work may consume resources.','A schedule makes work eligible; admission reserves capacity for it.'),
('Work that is admitted but never executed still consumes capacity, a conservative choice that favors explicit recovery over silent duplication.','Work that is admitted but never executed still consumes capacity. The reservation is the persisted admission row, not evidence that a process started. After interruption, reconcile that row with process and workspace state before releasing capacity; deleting it to clear a busy response can admit duplicate effects.'),
('This is consistency checking of trusted local records, not authentication: an account able to rewrite every record can fabricate a consistent history.','This is consistency checking of trusted local records, not authentication: an account able to rewrite every record can fabricate a consistent history. Chapter 3\'s same-user JUnit-forgery probe and Chapter 10\'s report-consumer regression produced false acceptance; those trust-boundary failures are documented, not fixed by this supervisor. Do not use these checks as evidence that candidate-writable reports are authoritative.')],
16:[
('The graph earns its place by exposing decisions that were becoming difficult to inspect inside one repair routine.','The graph exposes the next permitted action after each of those failures.'),
('A second command is useful only if it establishes something the first does not.','Before adding a second command, identify the failure it can detect that the first cannot.'),
('The next useful addition would be a distinct review receipt with a specific veto rule, not another Boolean named `approved` shared by humans, models and tests.','A review extension needs a distinct receipt and a specific veto rule. Reusing an `approved` Boolean for humans, models and tests would erase who made which decision.')],
17:[
('An operating agreement needs a stable address.','Keep the operating agreement at a stable repository path.'),
('Use forums that produce decisions, not recurring demonstrations.','Give each review forum a decision to make and a record to retain.'),
('The ownership map should make those missing decisions uncomfortable to leave blank.','Reject an ownership map that leaves those decisions unassigned.'),
('This is a useful outcome, not a failure to adopt enough autonomy. The goal is an operating envelope the team can explain and maintain.','Record the reduced scope and the evidence required to reconsider it.'),
('Day 30 can end with a useful HOLD decision and a much better understanding of the missing controls. It should never manufacture production authority because the plan ran out of calendar.','Day 30 can end with HOLD and an explicit list of missing controls. The calendar grants no production authority.')]
}
records=[]
for n,edits in changes.items():
 p=next((R/'revision/manuscript').glob(f'chapter-{n}-*.md'));s=p.read_text();before=O/(p.stem+'.before.md');assert not before.exists();before.write_text(s)
 for a,b in edits:assert s.count(a)==1,(n,a);s=s.replace(a,b)
 p.write_text(s);records.append({'chapter':n,'source':str(p.relative_to(R)),'before_sha256':hashlib.sha256(before.read_bytes()).hexdigest(),'after_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'edits':[{'before':a,'after':b} for a,b in edits]})
(O/'PROSE-EDITS.json').write_text(json.dumps(records,indent=2)+'\n')
print([(r['chapter'],len(r['edits'])) for r in records]);print(shutil.disk_usage(R))
