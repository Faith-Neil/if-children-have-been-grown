// 为什么有这个文件：编辑台读取本章问题清单并维护筛选、选中与段落高亮（APP-M2-T166）。
// 它解决什么问题：章节切换、提交新版本、项目里跑了新检查（项目版本变）时重新读取；
// 从检查页“定位”带来的问题在清单读到后交给编辑台定位一次。

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { userFacingMessage } from '../shared/api.ts';
import { DEFAULT_FILTER, fetchChapterIssues, paragraphMarkers, type ChapterIssue, type ChapterIssueList, type IssueFilter } from './chapter-issues-core.ts';
import { takeIssueFocus } from './issue-focus.ts';

const FOCUS_MS = 4000;

export function useChapterIssues(params: { projectId: string; chapterId: string; token: string | null; revision?: number; projectRevision?: number }) {
  const { projectId, chapterId, token, revision, projectRevision } = params;
  const [response, setResponse] = useState<{ key: string; data: ChapterIssueList } | null>(null);
  const requestKey = JSON.stringify([projectId, chapterId, revision, projectRevision, token]);
  const data = response?.key === requestKey ? response.data : null;
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<IssueFilter>(DEFAULT_FILTER);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [focusedKey, setFocusedKey] = useState<string | null>(null);
  const [pending, setPending] = useState<ChapterIssue | null>(null);
  const generation = useRef(0);
  const inFlight = useRef<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  const load = useCallback(() => {
    if (!chapterId || !token || revision === undefined) return;
    const key = requestKey;
    if (inFlight.current === key) return;
    abort.current?.abort();
    const controller = new AbortController(); abort.current = controller;
    inFlight.current = key;
    const current = ++generation.current;
    setLoading(true);
    fetchChapterIssues(projectId, chapterId, token, undefined, controller.signal).then(value => {
      if (current !== generation.current || value.chapter_id !== chapterId || value.project_id !== projectId || value.revision !== revision) return;
      setResponse({ key, data: value }); setError(null);
      const wanted = takeIssueFocus(chapterId);
      const hit = wanted ? value.items.find(item => item.issue_id === wanted || item.id === wanted) : undefined;
      if (hit) setPending(hit);
    }).catch(failure => {
      if (current === generation.current) setError(userFacingMessage(failure));
    }).finally(() => {
      if (current === generation.current) { inFlight.current = null; abort.current = null; setLoading(false); }
    });
  }, [projectId, chapterId, token, revision, requestKey]);

  useEffect(() => {
    setResponse(null); setFilter(DEFAULT_FILTER); setActiveId(null); setFocusedKey(null); setPending(null);
  }, [projectId, chapterId, token]);
  useEffect(() => {
    load();
    return () => { generation.current += 1; abort.current?.abort(); abort.current = null; inFlight.current = null; };
  }, [load]);
  useEffect(() => {
    if (!focusedKey) return;
    const timer = window.setTimeout(() => setFocusedKey(null), FOCUS_MS);
    return () => window.clearTimeout(timer);
  }, [focusedKey]);

  const markers = useMemo(() => paragraphMarkers(data?.items ?? []), [data]);
  return { data, loading, error, filter, setFilter, activeId, setActiveId, focusedKey, setFocusedKey, markers, reload: load,
    pending, clearPending: () => setPending(null) };
}
