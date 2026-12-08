{{- define "kb.labels" -}}
app.kubernetes.io/part-of: kestrel-bank
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end }}

{{- define "kb.image" -}}
{{- $root := index . 0 -}}{{- $name := index . 1 -}}
{{- if $root.Values.image.registry -}}{{ $root.Values.image.registry }}/{{- end -}}{{ $name }}:{{ $root.Values.image.tag }}
{{- end }}

{{- define "kb.dbSecret" -}}
{{- default "kestrel-db" .Values.database.existingSecret -}}
{{- end }}

{{- define "kb.dbHost" -}}
{{- if .Values.database.inCluster.enabled -}}kestrel-postgres{{- else -}}{{ .Values.database.external.host }}{{- end -}}
{{- end }}

{{- define "kb.dbPort" -}}
{{- if .Values.database.inCluster.enabled -}}5432{{- else -}}{{ .Values.database.external.port }}{{- end -}}
{{- end }}

{{- define "kb.dbSslmode" -}}
{{- if .Values.database.inCluster.enabled -}}disable{{- else -}}{{ .Values.database.external.sslmode }}{{- end -}}
{{- end }}

{{- define "kb.serviceUrls" -}}
{{- $root := . -}}
{{- $urls := dict -}}
{{- range $name, $svc := .Values.backend.services -}}
{{- if include "kb.serviceEnabled" (list $root $svc) -}}
{{- $_ := set $urls $name (printf "http://%s:8000" $name) -}}
{{- end -}}
{{- end -}}
{{- toJson $urls -}}
{{- end }}

{{/* "true" when a backend.services entry should render: no `requires`, or its values section is enabled. */}}
{{- define "kb.serviceEnabled" -}}
{{- $root := index . 0 -}}{{- $svc := index . 1 -}}
{{- if or (not $svc.requires) (index $root.Values $svc.requires).enabled -}}true{{- end -}}
{{- end }}
