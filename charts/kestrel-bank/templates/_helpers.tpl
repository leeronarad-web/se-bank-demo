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
{{- $urls := dict -}}
{{- range $name, $_ := .Values.backend.services -}}
{{- $_ := set $urls $name (printf "http://%s:8000" $name) -}}
{{- end -}}
{{- toJson $urls -}}
{{- end }}
