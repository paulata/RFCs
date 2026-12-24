"""Outcome counts in a folder of JUnit XML files (one nightly). Usage: python3 count_junit.py <dir>
"""
import sys, os, collections, xml.etree.ElementTree as ET
root=sys.argv[1]
tot=0; per=collections.Counter(); props=collections.Counter(); cls=collections.Counter(); files=0
retried=0; status=collections.Counter()
for dp,_,fs in os.walk(root):
    for f in fs:
        if not f.endswith('.xml'): continue
        files+=1
        try: t=ET.parse(os.path.join(dp,f))
        except ET.ParseError: continue
        art=os.path.relpath(dp,root).split(os.sep)[0]
        for tc in t.getroot().iter('testcase'):
            tot+=1; per[art]+=1
            c=tc.get('classname','')
            cls['PRIVATEUSE1' if c.endswith('PRIVATEUSE1') else ('oot_wrapper' if '__oot_wrapper' in c else 'other')]+=1
            for p in tc.iter('property'):
                n=p.get('name'); props[n if n!='tag' else 'tag']+=1
                if n=='result.retried': retried+=1
            st='passed'
            for k in ('failure','error','skipped'):
                if tc.find(k) is not None: st=k
            status[st]+=1
print('xml files',files,'testcases',tot)
print('classname kind',dict(cls))
print('status',dict(status))
print('props top',props.most_common(12))
print('largest artifacts',per.most_common(5))
print('model-ops-like artifacts (no .py classname)?')
