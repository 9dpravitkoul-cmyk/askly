import React, { useEffect, useMemo, useState } from 'react';
import { auth } from '../../lib/firebase';

import {
  Sparkles,
  MessageSquareText,
  FileText,
  Users,
  Play,
  Loader2,
  AlertCircle,
  CheckCircle2,
  Download,
  TrendingUp,
  Layers,
  Clock,
  Activity
} from 'lucide-react';

const API_BASE_URL = import.meta.env.VITE_AI_API_URL || 'http://127.0.0.1:8003'


// ==========================================
// 1. ANALYSIS OPTIONS
// ==========================================

const analysisOptions = [
  {
    id: 'survey',
    title: 'Survey Analysis',
    description: 'Discover common themes in audience feedback.',
    endpoint: '/ai/analyze-survey',
    icon: MessageSquareText
  },
  {
    id: 'summary',
    title: 'Feedback Summary',
    description: 'Identify important topics and representative responses.',
    endpoint: '/ai/summarize-survey',
    icon: FileText
  },
  {
    id: 'engagement',
    title: 'Engagement Intelligence',
    description: 'Understand participant activity and engagement patterns.',
    endpoint: '/ai/analyze-engagement',
    icon: Users
  }
];


// ==========================================
// 2. HELPER FUNCTIONS
// ==========================================

const number = (value) => {
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed : 0;
};

const formatPercent = (value) =>
  `${number(value).toFixed(1)}%`;

function getPayload(data) {
  return data?.results ?? data ?? {};
}


// ==========================================
// 3. CSV DOWNLOAD
// ==========================================

function downloadCSV(filename, rows) {

  if (!Array.isArray(rows) || rows.length === 0) {
    alert('No data available to download.');
    return;
  }

  const columns = [
    ...new Set(rows.flatMap(row => Object.keys(row)))
  ];

  const escapeCSV = (value) => {

    const text = Array.isArray(value)
      ? value.join('; ')
      : String(value ?? '');

    return `"${text.replace(/"/g, '""')}"`;
  };

  const csv = [
    columns.map(escapeCSV).join(','),
    ...rows.map(row =>
      columns.map(column => escapeCSV(row[column])).join(',')
    )
  ].join('\n');

  const blob = new Blob(
    ['\uFEFF' + csv],
    { type: 'text/csv;charset=utf-8;' }
  );

  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');

  link.href = url;
  link.download = filename;

  document.body.appendChild(link);
  link.click();
  link.remove();

  setTimeout(() => URL.revokeObjectURL(url), 1000);
}


// ==========================================
// 4. REUSABLE COMPONENTS
// ==========================================

function MetricCard({ icon: Icon, label, value, description }) {

  return (
    <div className="rounded-2xl border border-border bg-surface p-5 shadow-soft">

      <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary-soft text-primary">
        <Icon className="h-5 w-5" />
      </div>

      <p className="mt-4 text-sm text-muted">
        {label}
      </p>

      <h3 className="mt-1 text-3xl font-bold text-text">
        {value}
      </h3>

      {description && (
        <p className="mt-1 text-xs text-muted">
          {description}
        </p>
      )}

    </div>
  );
}


function ProgressBar({ value, color = 'bg-primary' }) {

  const width = Math.min(100, Math.max(0, number(value)));

  return (
    <div className="h-2.5 w-full overflow-hidden rounded-full bg-surface-tertiary">

      <div
        className={`h-full rounded-full transition-all duration-500 ${color}`}
        style={{ width: `${width}%` }}
      />

    </div>
  );
}


function KeywordList({ keywords }) {

  const items = Array.isArray(keywords)
    ? keywords
    : typeof keywords === 'string'
      ? keywords.split(',').map(item => item.trim()).filter(Boolean)
      : [];

  return (
    <div className="flex flex-wrap gap-2">

      {items.map((keyword, index) => (

        <span
          key={`${keyword}-${index}`}
          className="rounded-lg border border-border bg-surface-secondary px-2.5 py-1 text-xs font-medium text-muted"
        >
          {keyword}
        </span>

      ))}

    </div>
  );
}


// ==========================================
// 5. SURVEY ANALYSIS
// ==========================================

function SurveyResults({ data }) {

  const payload = getPayload(data);

  const clusters = Array.isArray(payload.clusters)
    ? payload.clusters
    : [];

  const surveyRows = clusters.flatMap(cluster =>

    (cluster.responses || []).map(response => ({

      theme: cluster.topic || 'General Feedback',
      cluster_id: cluster.cluster_id,
      response_count: cluster.response_count,
      percentage: cluster.percentage,
      keywords: cluster.keywords,
      response

    }))
  );

  return (

    <div className="space-y-5">

      {/* METRICS */}

      <div className="grid gap-4 sm:grid-cols-3">

        <MetricCard
          icon={MessageSquareText}
          label="Total responses"
          value={payload.total_responses ?? 0}
          description="Feedback analysed"
        />

        <MetricCard
          icon={Layers}
          label="Themes discovered"
          value={clusters.length}
          description="Automatically identified groups"
        />

        <MetricCard
          icon={TrendingUp}
          label="Silhouette score"
          value={number(payload.silhouette_score).toFixed(3)}
          description="Clustering quality indicator"
        />

      </div>


      {/* FEEDBACK DISTRIBUTION */}

      <div className="rounded-2xl border border-border bg-surface p-5">

        <h3 className="font-bold text-text">
          Feedback distribution
        </h3>

        <p className="mt-1 text-xs text-muted">
          See which topics receive the most audience feedback.
        </p>

        <div className="mt-5 space-y-5">

          {clusters.map(cluster => {

            const theme = cluster.topic || 'General Feedback';

            return (

              <div key={cluster.cluster_id}>

                <div className="mb-2 flex justify-between gap-3 text-sm">

                  <span className="font-semibold text-text">
                    {theme}
                  </span>

                  <span className="text-muted">
                    {cluster.response_count} responses · {formatPercent(cluster.percentage)}
                  </span>

                </div>

                <ProgressBar value={cluster.percentage} />

              </div>

            );
          })}

        </div>

      </div>


      {/* AUDIENCE FEEDBACK CARDS */}

      <div>

        <div className="mb-4">

          <h3 className="text-lg font-bold text-text">
            What your audience is saying
          </h3>

          <p className="mt-1 text-xs text-muted">
            Feedback grouped into meaningful themes.
          </p>

        </div>

        <div className="grid gap-4 lg:grid-cols-2">

          {clusters.map(cluster => {

            const theme = cluster.topic || 'General Feedback';

            return (

              <div
                key={cluster.cluster_id}
                className="rounded-2xl border border-border bg-surface p-5"
              >

                <div className="flex items-start justify-between gap-3">

                  <div>

                    <h3 className="font-bold text-text">
                      {theme}
                    </h3>

                    <p className="mt-1 text-xs text-muted">
                      Feedback theme
                    </p>

                  </div>

                  <span className="rounded-full bg-primary-soft px-3 py-1 text-xs font-semibold text-primary">
                    {cluster.response_count} responses
                  </span>

                </div>


                {/* KEYWORDS */}

                <div className="mt-4">

                  <p className="mb-2 text-xs font-semibold text-muted">
                    Key topics
                  </p>

                  <KeywordList keywords={cluster.keywords} />

                </div>


                {/* REPRESENTATIVE FEEDBACK */}

                <div className="mt-5 rounded-xl bg-surface-secondary p-4">

                  <p className="text-xs font-semibold text-muted">
                    Representative feedback
                  </p>

                  <p className="mt-2 text-sm leading-relaxed text-text">
                    "{cluster.representative_response}"
                  </p>

                </div>


                {/* ALL RESPONSES */}

                <details className="mt-4">

                  <summary className="cursor-pointer text-xs font-semibold text-primary">
                    View all {cluster.responses?.length ?? 0} responses
                  </summary>

                  <ul className="mt-3 space-y-2">

                    {(cluster.responses || []).map((response, index) => (

                      <li
                        key={index}
                        className="rounded-lg border border-border p-3 text-xs text-muted"
                      >
                        {response}
                      </li>

                    ))}

                  </ul>

                </details>

              </div>

            );
          })}

        </div>

      </div>


      {/* CSV DOWNLOAD */}

      <button
        type="button"
        disabled={surveyRows.length === 0}
        onClick={() =>
          downloadCSV('askly-survey-analysis.csv', surveyRows)
        }
        className="inline-flex items-center gap-2 rounded-xl border border-border px-4 py-2.5 text-sm font-semibold text-text hover:bg-surface-secondary disabled:opacity-50"
      >

        <Download className="h-4 w-4" />

        Download Survey Report

      </button>

    </div>
  );
}


// ==========================================
// 6. FEEDBACK SUMMARY
// ==========================================

function SummaryResults({ data }) {

  const payload = getPayload(data);

  const topics = Array.isArray(payload.topics)
    ? payload.topics
    : [];

  const summaryRows = topics.map(topic => ({

    topic: topic.topic,
    response_count: topic.response_count,
    percentage: topic.percentage,
    keywords: topic.keywords,
    summary: topic.summary,
    responses: (topic.responses || []).join(' | ')

  }));

  return (

    <div className="space-y-5">

      {/* METRICS */}

      <div className="grid gap-4 sm:grid-cols-3">

        <MetricCard
          icon={MessageSquareText}
          label="Total responses"
          value={payload.total_responses ?? 0}
        />

        <MetricCard
          icon={Layers}
          label="Topics identified"
          value={payload.number_of_topics ?? topics.length}
        />

        <MetricCard
          icon={TrendingUp}
          label="Silhouette score"
          value={number(payload.silhouette_score).toFixed(3)}
        />

      </div>


      {/* FEEDBACK DISTRIBUTION */}

      <div className="rounded-2xl border border-border bg-surface p-5">

        <h3 className="font-bold text-text">
          Feedback themes
        </h3>

        <p className="mt-1 text-xs text-muted">
          Common topics extracted from audience responses.
        </p>

        <div className="mt-5 space-y-5">

          {topics.map(topic => (

            <div key={topic.topic_id}>

              <div className="mb-2 flex justify-between gap-3 text-sm">

                <span className="font-semibold text-text">
                  {topic.topic}
                </span>

                <span className="text-muted">
                  {topic.response_count} responses · {formatPercent(topic.percentage)}
                </span>

              </div>

              <ProgressBar
                value={topic.percentage}
                color="bg-indigo-500"
              />

            </div>

          ))}

        </div>

      </div>


      {/* SUMMARY CARDS */}

      <div className="grid gap-4 lg:grid-cols-2">

        {topics.map(topic => (

          <div
            key={topic.topic_id}
            className="rounded-2xl border border-border bg-surface p-5"
          >

            <div className="flex items-center justify-between gap-3">

              <h3 className="font-bold text-text">
                {topic.topic}
              </h3>

              <span className="rounded-full bg-indigo-500/10 px-3 py-1 text-xs font-semibold text-indigo-600">
                {topic.response_count} responses
              </span>

            </div>


            {/* KEYWORDS */}

            <div className="mt-4">

              <p className="mb-2 text-xs font-semibold text-muted">
                Keywords
              </p>

              <KeywordList keywords={topic.keywords} />

            </div>


            {/* SUMMARY */}

            <div className="mt-5 rounded-xl bg-surface-secondary p-4">

              <p className="text-xs font-semibold text-muted">
                Representative feedback
              </p>

              <p className="mt-2 text-sm leading-relaxed text-text">
                {topic.summary}
              </p>

            </div>


            {/* ORIGINAL RESPONSES */}

            <details className="mt-4">

              <summary className="cursor-pointer text-xs font-semibold text-primary">
                View original responses
              </summary>

              <ul className="mt-3 space-y-2">

                {(topic.responses || []).map((response, index) => (

                  <li
                    key={index}
                    className="rounded-lg border border-border p-3 text-xs text-muted"
                  >
                    {response}
                  </li>

                ))}

              </ul>

            </details>

          </div>

        ))}

      </div>


      {/* CSV DOWNLOAD */}

      <button
        type="button"
        disabled={summaryRows.length === 0}
        onClick={() =>
          downloadCSV('askly-feedback-summary.csv', summaryRows)
        }
        className="inline-flex items-center gap-2 rounded-xl border border-border px-4 py-2.5 text-sm font-semibold text-text hover:bg-surface-secondary disabled:opacity-50"
      >

        <Download className="h-4 w-4" />

        Download Feedback Report

      </button>

    </div>
  );
}


// ==========================================
// 7. ENGAGEMENT INTELLIGENCE
// ==========================================

function EngagementResults({ data }) {

  const payload = data || {};

  // Engagement API returns participant records
  // inside the results array.

  const participants = Array.isArray(payload.results)
    ? payload.results
    : Array.isArray(payload)
      ? payload
      : [];

  const categories = [

    {
      label: 'Highly Engaged',
      color: 'bg-emerald-500'
    },

    {
      label: 'Moderately Engaged',
      color: 'bg-amber-500'
    },

    {
      label: 'Low Engagement',
      color: 'bg-rose-500'
    }

  ];


  // CATEGORY COUNTS

  const counts = categories.map(category => ({

    ...category,

    count: participants.filter(
      item => item.engagement_category === category.label
    ).length

  }));


  // AVERAGE PARTICIPATION

  const averageParticipation = participants.length

    ? participants.reduce(
        (sum, item) => sum + number(item.participation_rate),
        0
      ) / participants.length

    : 0;


  // TOTAL VOTES

  const totalVotes = participants.reduce(
    (sum, item) => sum + number(item.total_votes),
    0
  );


  // CSV DATA

  const participantRows = participants.map(item => ({

    participant_id: item.participant_id,
    total_questions: item.total_questions,
    questions_attempted: item.questions_attempted,
    participation_rate: item.participation_rate,
    total_votes: item.total_votes,
    engagement_score: item.engagement_score,
    engagement_category: item.engagement_category

  }));


  return (

    <div className="space-y-5">

      {/* METRICS */}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">

        <MetricCard
          icon={Users}
          label="Participants analysed"
          value={payload.total_participants ?? participants.length}
        />

        <MetricCard
          icon={Activity}
          label="Average participation"
          value={formatPercent(averageParticipation)}
        />

        <MetricCard
          icon={Activity}
          label="Total votes"
          value={totalVotes}
          description="Votes submitted in this session"
        />

      </div>


      {/* ENGAGEMENT DISTRIBUTION */}

      <div className="rounded-2xl border border-border bg-surface p-5">

        <h3 className="font-bold text-text">
          Engagement distribution
        </h3>

        <p className="mt-1 text-xs text-muted">
          Participant classification based on activity patterns.
        </p>

        <div className="mt-5 space-y-5">

          {counts.map(category => (

            <div key={category.label}>

              <div className="mb-2 flex justify-between gap-3 text-sm">

                <span className="font-medium text-text">
                  {category.label}
                </span>

                <span className="text-muted">

                  {category.count} participants (

                  {formatPercent(

                    participants.length
                      ? category.count / participants.length * 100
                      : 0

                  )})

                </span>

              </div>

              <ProgressBar
                value={
                  participants.length
                    ? category.count / participants.length * 100
                    : 0
                }
                color={category.color}
              />

            </div>

          ))}

        </div>

      </div>


      {/* PARTICIPANT TABLE */}

      <div className="overflow-hidden rounded-2xl border border-border bg-surface">

        <div className="border-b border-border p-5">

          <h3 className="font-bold text-text">
            Participant engagement details
          </h3>

          <p className="mt-1 text-xs text-muted">
            Activity-based participant analysis, not academic scoring.
          </p>

        </div>


        <div className="overflow-x-auto">

          <table className="w-full text-left text-sm">

            <thead className="bg-surface-secondary text-xs text-muted">

              <tr>

                <th className="px-4 py-3">Participant</th>

                <th className="px-4 py-3">Questions attempted</th>

                <th className="px-4 py-3">Participation</th>

                <th className="px-4 py-3">Total votes</th>

                <th className="px-4 py-3">Engagement score</th>

                <th className="px-4 py-3">Category</th>

              </tr>

            </thead>


            <tbody className="divide-y divide-border">

              {participants.map((participant, index) => (

                <tr
                  key={participant.participant_id || index}
                  className="hover:bg-surface-secondary/60"
                >

                  <td className="whitespace-nowrap px-4 py-3 font-semibold text-text">
                    {participant.participant_id || `Participant ${index + 1}`}
                  </td>

                  <td className="px-4 py-3 text-text">
                    {participant.questions_attempted ?? '-'}
                  </td>

                  <td className="px-4 py-3 text-text">
                    {formatPercent(participant.participation_rate)}
                  </td>

                  <td className="px-4 py-3 text-muted">
                    {participant.total_votes ?? 0}
                  </td>

                  <td className="px-4 py-3 font-medium text-text">
                    {number(participant.engagement_score).toFixed(3)}
                  </td>

                  <td className="whitespace-nowrap px-4 py-3">

                    <span
                      className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                        participant.engagement_category === 'Highly Engaged'
                          ? 'bg-emerald-500/10 text-emerald-600'
                          : participant.engagement_category === 'Moderately Engaged'
                            ? 'bg-amber-500/10 text-amber-600'
                            : 'bg-rose-500/10 text-rose-600'
                      }`}
                    >
                      {participant.engagement_category || 'Unclassified'}
                    </span>

                  </td>

                </tr>

              ))}

            </tbody>

          </table>

        </div>


        {participants.length === 0 && (

          <p className="p-5 text-sm text-muted">
            No participant records returned by the API.
          </p>

        )}

      </div>


      {/* CSV DOWNLOAD */}

      <button
        type="button"
        disabled={participantRows.length === 0}
        onClick={() =>
          downloadCSV('askly-engagement-analysis.csv', participantRows)
        }
        className="inline-flex items-center gap-2 rounded-xl border border-border px-4 py-2.5 text-sm font-semibold text-text hover:bg-surface-secondary disabled:opacity-50"
      >

        <Download className="h-4 w-4" />

        Download Engagement Report

      </button>


      <p className="text-xs leading-relaxed text-muted">
        Engagement categories describe participation behaviour.
        They do not measure knowledge, intelligence or academic ability.
      </p>

    </div>
  );
}


// ==========================================
// 8. MAIN AI INSIGHTS COMPONENT
// ==========================================

export default function AIInsightsView({ sessions = [], user }) {
  const [selectedSessionId, setSelectedSessionId] = useState('');
  const [loadingId, setLoadingId] = useState(null);
  const [results, setResults] = useState({});
  const [errors, setErrors] = useState({});

  const hostSessions = useMemo(
    () => sessions.filter((session) => session.ownerUid === user?.uid),
    [sessions, user?.uid]
  );

  const selectedSession = useMemo(
    () => hostSessions.find((session) => session.id === selectedSessionId) || null,
    [hostSessions, selectedSessionId]
  );

  const sessionData = selectedSession ? { sessionId: selectedSession.id } : null;

  useEffect(() => {
    if (!selectedSessionId && hostSessions.length > 0) {
      setSelectedSessionId(hostSessions[0].id);
    }
    if (selectedSessionId && !hostSessions.some((session) => session.id === selectedSessionId)) {
      setSelectedSessionId(hostSessions[0]?.id || '');
    }
  }, [hostSessions, selectedSessionId]);

  useEffect(() => {
    setResults({});
    setErrors({});
  }, [selectedSessionId]);

  // Send the selected Firestore session to the FastAPI ML service.
  const runAnalysis = async (option) => {
    if (!sessionData) return;

    setLoadingId(option.id);
    setErrors((current) => ({
      ...current,
      [option.id]: ''
    }));

    try {
      const authenticatedUser = auth?.currentUser || user;

      if (!authenticatedUser) {
        throw new Error('Please sign in again to use AI Insights.');
      }

      const idToken = await authenticatedUser.getIdToken();

      const requestBody = { session_id: sessionData.sessionId };

      const response = await fetch(
        `${API_BASE_URL}${option.endpoint}`,
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${idToken}`
          },
          body: JSON.stringify(requestBody)
        }
      );

      let responseData;

      try {
        responseData = await response.json();
      } catch {
        throw new Error('The ML service returned an invalid response.');
      }

      if (!response.ok) {
        const detail = responseData?.detail;

        if (response.status === 401) {
          throw new Error(
            'Authentication failed. Please sign out and sign in again.'
          );
        }

        if (response.status === 403) {
          throw new Error(
            'You are not authorized to analyse this session.'
          );
        }

        throw new Error(
          typeof detail === 'string'
            ? detail
            : 'The ML service could not analyse this session.'
        );
      }

      setResults((current) => ({
        ...current,
        [option.id]: responseData
      }));

    } catch (error) {
      console.error(`Askly ${option.title} failed:`, error);

      setErrors((current) => ({
        ...current,
        [option.id]:
          error.message ||
          'Could not connect to the ML service. Check that FastAPI is running.'
      }));

    } finally {
      setLoadingId(null);
    }
  };

  return (
    <section className="space-y-6">
      <div className="flex flex-col gap-3 border-b border-border pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary-soft text-primary">
              <Sparkles className="h-5 w-5" />
            </div>
            <h2 className="text-xl font-bold tracking-tight text-text">AI Insights</h2>
          </div>
          <p className="mt-2 max-w-2xl text-sm text-muted">
            Analyse feedback and participant activity from one of your live Askly sessions.
          </p>
        </div>
        <span className="w-fit rounded-full border border-emerald-500/20 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-600">
          Firestore Connected
        </span>
      </div>

      <div className="rounded-2xl border border-primary/20 bg-primary-soft/40 p-4">
        <div className="flex items-start gap-3">
          <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
          <div>
            <h3 className="text-sm font-bold text-text">Live session data</h3>
            <p className="mt-1 text-xs leading-relaxed text-muted">
            Select a session. The AI service verifies access and loads its questions and votes directly from Firestore for analysis.
            </p>
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-border bg-surface p-5">
        <label htmlFor="askly-ai-session" className="mb-2 block text-sm font-semibold text-text">
          Select a session
        </label>
        <select
          id="askly-ai-session"
          value={selectedSessionId}
          onChange={(event) => setSelectedSessionId(event.target.value)}
          disabled={hostSessions.length === 0}
          className="w-full rounded-xl border border-border bg-surface px-3 py-3 text-sm text-text outline-none focus:border-primary disabled:opacity-60"
        >
          {hostSessions.length === 0 ? (
            <option value="">No sessions found</option>
          ) : (
            hostSessions.map((session) => (
              <option key={session.id} value={session.id}>
                {session.surveyTitle || 'Untitled survey'} — {session.status || 'Unknown status'}
              </option>
            ))
          )}
        </select>

        {sessionData && (
          <p className="mt-3 text-xs text-muted">
            Questions and votes are loaded securely by the AI service from Firestore when you run an analysis.
          </p>
        )}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        {analysisOptions.map((option) => {
          const Icon = option.icon;
          const isLoading = loadingId === option.id;
          const result = results[option.id];
          const error = errors[option.id];
          return (
            <div key={option.id} className="flex flex-col rounded-2xl border border-border bg-surface p-5 shadow-soft">
              <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary-soft text-primary">
                <Icon className="h-5 w-5" />
              </div>
              <h3 className="mt-4 text-base font-bold text-text">{option.title}</h3>
              <p className="mt-2 min-h-10 text-sm leading-relaxed text-muted">{option.description}</p>
              <button
                type="button"
                onClick={() => runAnalysis(option)}
                disabled={!sessionData || loadingId !== null}
                className="mt-5 inline-flex min-h-10 items-center justify-center gap-2 rounded-xl bg-primary px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-primary-hover disabled:cursor-not-allowed disabled:opacity-60"
              >
                {isLoading ? <><Loader2 className="h-4 w-4 animate-spin" /> Running Analysis...</> : <><Play className="h-4 w-4" /> Run Analysis</>}
              </button>
              {error && (
                <div className="mt-4 flex items-start gap-2 rounded-xl border border-amber-500/20 bg-amber-500/5 p-3 text-xs text-amber-700">
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
                  <span>{error}</span>
                </div>
              )}
              {result && <CheckCircle2 className="mt-3 h-4 w-4 text-emerald-600" />}
            </div>
          );
        })}
      </div>

      {results.survey && <div className="space-y-4"><h2 className="border-b border-border pb-3 text-lg font-bold text-text">Audience Feedback Insights</h2><SurveyResults data={results.survey} /></div>}
      {results.summary && <div className="space-y-4"><h2 className="border-b border-border pb-3 text-lg font-bold text-text">Feedback Summary</h2><SummaryResults data={results.summary} /></div>}
      {results.engagement && <div className="space-y-4"><h2 className="border-b border-border pb-3 text-lg font-bold text-text">Engagement Intelligence</h2><EngagementResults data={results.engagement} /></div>}

      <p className="text-xs leading-relaxed text-muted">
        Engagement analysis will describe participation activity only. It will not measure knowledge, intelligence or academic performance. Feedback summaries are currently extractive, not generative AI summaries.
      </p>
    </section>
  );
}
