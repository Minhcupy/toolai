# TOOLAI - Kế hoạch phát triển Media/AI Worker

## 1. Vai trò của project

`toolai` là worker Python chuyên thực thi các bước xử lý media và AI. Project này chịu trách nhiệm:

- Nhận command thực thi một stage từ RabbitMQ.
- Tải input asset từ MinIO/S3-compatible object storage.
- Chạy FFmpeg/FFprobe và model hoặc API AI phù hợp.
- Báo heartbeat/progress trong khi xử lý job dài.
- Upload artifact/manifest kết quả lên object storage.
- Phát event `started`, `progress`, `completed` hoặc `failed` về RabbitMQ.
- Dọn file tạm và giải phóng CPU/GPU/RAM sau mỗi task.

`toolai` **không** quản lý user/project, không nhận upload từ Frontend, không quyết định thứ tự toàn pipeline và không ghi trực tiếp vào database nghiệp vụ của `tool`.

## 2. Vị trí trong kiến trúc

```text
toolfe
  |-- REST/SSE ----------------------> tool
  |-- upload/download bằng URL ký ---> MinIO/S3
                                          ^
tool -- command --> RabbitMQ --> toolqueue |  (orchestrator)
                               |          |
                               +--> toolai +  (stage executor)
                                     |
                                     +--> STT / Translation / TTS providers
```

Phân chia trách nhiệm bắt buộc:

- `tool`: source of truth cho project, job, transcript, output và quyền truy cập.
- `toolqueue`: state machine, dependency, retry, timeout, cancel, DLQ và scheduling.
- `toolai`: thực thi stage theo command; không tự điều phối stage tiếp theo.
- `toolfe`: upload, theo dõi tiến độ và biên tập kết quả.

## 3. Công nghệ đề xuất

- Python 3.11 cho mức tương thích tốt với thư viện AI; chỉ nâng phiên bản sau khi test toàn bộ model/provider.
- FastAPI + Uvicorn cho API nội bộ: `/health`, `/ready`, `/metrics` và preview có kiểm soát.
- Pydantic + pydantic-settings cho message/config validation.
- Pika cho RabbitMQ AMQP consumer/publisher.
- FFmpeg/FFprobe gọi bằng `subprocess` với argument list, tuyệt đối không ghép lệnh shell từ input người dùng.
- boto3 hoặc MinIO SDK cho object storage; chọn một adapter nội bộ để có thể đổi provider.
- httpx cho API AI bên ngoài.
- pytest, pytest-asyncio và testcontainers cho test.
- structlog hoặc logging JSON; OpenTelemetry và Prometheus cho observability.
- Các thư viện AI như PyTorch, faster-whisper, pyannote chỉ thêm khi phase tương ứng bắt đầu.

Không dùng `FastAPI BackgroundTasks` để chạy render/STT dài. Worker RabbitMQ là process riêng. Không dùng Celery trong MVP vì `toolqueue` đã quản lý orchestration, retry và scheduling.

## 4. Process và cách deploy

Cùng một codebase nhưng tách process/container theo vai trò:

```text
toolai-api       FastAPI health/metrics/internal preview
toolai-cpu       probe, extract, subtitle, audio mix, QC nhẹ
toolai-ai        STT, diarization, translation, TTS
toolai-gpu       local model, lip-sync hoặc inference GPU
toolai-render    encode/render FFmpeg nặng
```

MVP chỉ cần `toolai-api` và một `toolai-worker`. Khi có tải thực tế mới tách CPU/GPU/render. Mỗi container chọn queue bằng biến `WORKER_ROLE`; không tạo fork code riêng.

## 5. Cấu trúc source đề xuất

```text
toolai/
  app/
    main.py                    # FastAPI internal API
    worker.py                  # RabbitMQ consumer entrypoint
    config.py
    bootstrap.py
    messaging/
      consumer.py
      publisher.py
      topology.py
      schemas.py
    stages/
      base.py
      registry.py
      probe_media.py
      extract_audio.py
      detect_scenes.py
      diarize.py
      transcribe.py
      translate.py
      align_segments.py
      synthesize_speech.py
      mix_audio.py
      generate_subtitle.py
      render_video.py
      quality_check.py
    providers/
      stt/
      translation/
      tts/
      vision/
    media/
      ffmpeg.py
      ffprobe.py
      audio.py
      video.py
      subtitle.py
    storage/
      base.py
      s3.py
    domain/
      commands.py
      events.py
      artifacts.py
      errors.py
    observability/
      logging.py
      metrics.py
      tracing.py
    security/
      paths.py
      content.py
  tests/
    unit/
    integration/
    fixtures/
  scripts/
  pyproject.toml
  Dockerfile
  .env.example
  readmegpt.md
```

## 6. Stage contract

Mọi stage implement cùng một interface logic:

```python
class Stage:
    name: str

    def validate(self, command): ...
    def execute(self, context): ...
    def cancel(self, context): ...
    def cleanup(self, context): ...
```

`StageContext` tối thiểu có:

- `event_id`, `correlation_id`, `project_id`, `job_id`.
- `stage`, `attempt`, `pipeline_version`.
- Input artifact references và config snapshot.
- Workspace tạm đã được tạo an toàn.
- Cancellation token và progress callback.
- Storage/provider clients đã inject.

Output stage không phải local path tùy ý. Stage trả về danh sách artifact đã upload gồm `type`, `objectKey`, `checksum`, `size`, `mimeType`, `durationMs`, `metadata` và `producerVersion`.

## 7. Message contract

Envelope dùng chung với `toolqueue`:

```json
{
  "eventId": "uuid",
  "eventType": "media.stage.execute",
  "eventVersion": 1,
  "occurredAt": "2026-01-01T00:00:00Z",
  "correlationId": "uuid",
  "causationId": "uuid",
  "projectId": "uuid",
  "jobId": "uuid",
  "attempt": 1,
  "payload": {
    "stage": "TRANSCRIBE",
    "inputs": [],
    "config": {}
  }
}
```

Worker phát:

- `media.stage.started.v1`
- `media.stage.progress.v1`
- `media.stage.completed.v1`
- `media.stage.failed.v1`
- `media.stage.cancelled.v1`

Quy tắc:

- Message chỉ chứa metadata/object key, không chứa binary hoặc transcript lớn.
- Validate schema và stage allowlist trước khi tải input.
- Manual ack chỉ sau khi artifact/event kết quả đã được xác nhận an toàn.
- Command trùng phải trả lại cùng kết quả hoặc nhận biết task đã hoàn thành; không render/charge lần hai.
- Progress được throttle, không phát event theo từng frame/token.
- Event lỗi có `errorCode`, `retryable`, `stage`, `provider`, `sanitizedMessage`; không phát stack trace hoặc secret.

## 8. Artifact và thư mục tạm

Object key do hệ thống tạo, ví dụ:

```text
workspaces/{workspaceId}/projects/{projectId}/jobs/{jobId}/
  input/source.mp4
  attempts/{attempt}/probe/metadata.json
  attempts/{attempt}/audio/source.wav
  attempts/{attempt}/transcript/transcript.json
  attempts/{attempt}/translation/vi.json
  attempts/{attempt}/tts/segments/000001.wav
  attempts/{attempt}/subtitle/vi.srt
  attempts/{attempt}/render/output.mp4
  final/manifest.json
```

Quy tắc:

- Mỗi task có temporary directory riêng, tạo từ thư mục gốc đã cấu hình.
- Xác minh resolved path vẫn nằm trong temporary root.
- Không dùng filename/object key người dùng làm local path trực tiếp.
- Artifact ghi vào prefix theo attempt; chỉ promote manifest/output hợp lệ sau QC.
- Cleanup chạy trong `finally`; có janitor dọn task bị crash theo TTL.
- Kiểm tra dung lượng đĩa trước khi tải/render và giới hạn tổng temp storage.

## 9. Pipeline stage chi tiết

### `PROBE_MEDIA`

- Dùng FFprobe lấy codec, duration, resolution, FPS, stream và rotation.
- Kiểm tra duration/size/resolution/codec theo policy.
- Phát metadata chuẩn hóa, không tin extension/MIME do client gửi.

### `EXTRACT_AUDIO`

- Tạo audio chuẩn cho STT, ưu tiên mono PCM 16 kHz khi provider/model yêu cầu.
- Giữ source audio riêng cho bước mix cuối.
- Tạo checksum và duration để kiểm tra tính toàn vẹn.

### `DETECT_SCENES`

- Phát scene boundaries và keyframe/thumbnail references.
- MVP có thể dùng histogram/scene filter; action/vision model để phase sau.

### `DIARIZE`

- Phân đoạn speaker, không tự suy đoán danh tính thật.
- Lưu speaker label ẩn danh như `SPEAKER_00` và confidence.

### `TRANSCRIBE`

- Trả segment + word timestamps khi provider/model hỗ trợ.
- Lưu ngôn ngữ phát hiện, confidence, model/provider/version.
- Video dài được chunk có overlap và merge deterministically.

### `TRANSLATE`

- Dịch theo segment nhưng cung cấp context lân cận/glossary.
- Không thay đổi timestamp ở bước dịch.
- Giữ source, translated text và provider/model/version.

### `ALIGN_SEGMENTS`

- Ghép word timestamp, speaker và scene boundaries.
- Chia/gộp câu để tránh cắt ngang cảnh và giữ tốc độ subtitle hợp lý.
- Trả cảnh báo khi translated speech khó vừa slot.

### `SYNTHESIZE_SPEECH`

- Chọn voice theo speaker/language từ config đã được Backend duyệt.
- Tạo audio từng segment để retry/redub cục bộ.
- Lưu duration, sample rate, provider request ID và usage; không log text nhạy cảm.

### `MIX_AUDIO`

- Căn audio vào timeline bằng khoảng lặng/time-stretch trong giới hạn chất lượng.
- Duck source speech khi dubbing nhưng có thể giữ ambience/music.
- Chuẩn hóa loudness và chống clipping.

### `GENERATE_SUBTITLE`

- Sinh SRT/VTT cho MVP, ASS cho style nâng cao.
- Kiểm tra overlap, timestamp tăng dần, CPS và encoding UTF-8.

### `RENDER_VIDEO`

- Mux dub audio, subtitle soft/burn-in và video source.
- Khi có thể, copy video stream thay vì re-encode; chỉ encode khi burn-in/transform cần.
- Gửi progress từ FFmpeg theo thời lượng, không parse text log thiếu ổn định.

### `QUALITY_CHECK`

- FFprobe output, checksum, duration drift, stream/codec, audio peak/loudness.
- Kiểm tra subtitle nằm trong duration và số segment/audio artifact đầy đủ.
- Chỉ completed khi output/manifest đọc lại được từ storage.

## 10. Đồng bộ âm thanh, hành động và khẩu hình

Chất lượng được phát triển theo ba cấp:

1. **Timing sync - MVP:** word timestamp, segment slot, chèn silence, time-stretch TTS trong giới hạn và kiểm tra duration drift.
2. **Scene/action aware:** scene cut, OCR và vision metadata hỗ trợ chia câu/dịch đúng ngữ cảnh; không dùng vision để tự động kết luận danh tính hoặc thuộc tính nhạy cảm.
3. **Lip-sync nâng cao:** chạy model GPU sau khi audio final đã khóa; phải có consent/policy flag, provenance/model version và nhãn nội dung AI phù hợp.

Không hứa đồng bộ tuyệt đối. Mỗi stage phải xuất confidence/warning để Frontend cho phép human review.

## 11. Provider abstraction

Mỗi nhóm AI có protocol/adapter riêng:

```text
STTProvider.transcribe(...)
TranslationProvider.translate(...)
TTSProvider.synthesize(...)
VisionProvider.analyze(...)
```

Quy tắc:

- Domain/stage không import SDK provider trực tiếp.
- Chuẩn hóa error thành `AUTH`, `INVALID_INPUT`, `RATE_LIMIT`, `TIMEOUT`, `UNAVAILABLE`, `CONTENT_POLICY`, `INTERNAL`.
- Ghi model/provider/version và usage vào artifact/event.
- Timeout, concurrency limit và circuit breaker cấu hình theo provider.
- Provider fallback chỉ do policy/config cho phép; không âm thầm đổi giọng/model làm thay đổi chất lượng.
- Secret chỉ lấy từ environment/secret manager, không nằm trong command hoặc repository.

## 12. Các phase triển khai

### Phase 0 - Python foundation và contract

Mục tiêu: worker skeleton chạy được, an toàn và có test.

- Khởi tạo `pyproject.toml`, package structure, lint/format/type check và pytest.
- FastAPI với `/health`, `/ready`, `/metrics`; worker entrypoint riêng.
- Pydantic settings, JSON logging, correlation ID và graceful shutdown.
- Message/event models v1 đồng bộ với `toolqueue`.
- RabbitMQ consumer/publisher có manual ack, publisher confirm và reconnect.
- Storage adapter cho MinIO/S3 và secure temporary workspace.
- Dockerfile có FFmpeg/FFprobe, chạy non-root và có healthcheck.

**Hoàn thành khi:** API/worker khởi động trong container, nhận command giả, validate/deduplicate, upload artifact mẫu, phát completed event và test pass.

### Phase 1 - Media foundation

Mục tiêu: xử lý video không dùng AI nhưng tạo artifact tin cậy.

- Stage registry và interface chung.
- `PROBE_MEDIA`, `EXTRACT_AUDIO`, thumbnail và `QUALITY_CHECK` cơ bản.
- FFmpeg wrapper dùng argument list, timeout/cancel và progress callback.
- Policy duration, resolution, codec, disk/RAM limit.
- Cleanup temp kể cả khi exception/cancel.
- Golden fixture ngắn có video/audio/rotation/Unicode filename.

**Hoàn thành khi:** một video hợp lệ sinh metadata/audio/thumbnail đúng; file hỏng, codec lạ, hết disk và cancel được xử lý có error code rõ ràng.

### Phase 2 - STT, transcript và subtitle MVP

Mục tiêu: từ video tạo transcript có timing và subtitle nguồn.

- STT provider interface; triển khai một provider trước.
- Chunk audio dài có overlap, merge không trùng từ và bảo toàn timestamp.
- Language detection, segment/word timestamp, confidence và model version.
- Sinh transcript JSON chuẩn và SRT/VTT UTF-8.
- Diarization để feature flag; không chặn MVP nếu chưa ổn định.
- Cache theo input checksum + model/config version.

**Hoàn thành khi:** fixture nhiều độ dài/ngôn ngữ sinh transcript timestamp hợp lệ, retry không gọi provider/charge lại khi artifact đã hoàn thành.

### Phase 3 - Dịch và lồng tiếng khớp timeline

Mục tiêu: tạo bản dịch, dubbed audio và video đầu ra cơ bản.

- Translation và TTS provider interfaces; glossary/context support.
- Map voice mặc định và theo speaker.
- TTS từng segment, duration measurement, silence placement và time-stretch có giới hạn.
- Mix dubbed audio với source ambience, loudness normalization.
- Generate translated SRT/VTT.
- Render video với dub audio và tùy chọn soft/burn-in subtitle.
- QC duration, stream, audio clipping và subtitle bounds.

**Hoàn thành khi:** video mẫu đi từ audio nguồn tới video dịch hoàn chỉnh, lệch duration nằm trong ngưỡng cấu hình và mọi artifact truy vết được provider/model/version.

### Phase 4 - Scene/action aware và human preview

Mục tiêu: cải thiện ngữ cảnh và cho preview rẻ trước final render.

- Scene detection và scene marker artifact.
- OCR/frame sampling có giới hạn; không gửi toàn video tới vision provider nếu không cần.
- Align segment với scene boundaries và cảnh báo câu vượt cảnh.
- Preview một segment/range; redub chỉ segment thay đổi.
- Diarization ổn định hơn, speaker-to-voice mapping và reuse artifact.
- Quality scoring/warnings cho confidence thấp, speech overflow, subtitle CPS cao.

**Hoàn thành khi:** chỉnh text/voice một đoạn chỉ chạy downstream cần thiết và preview/final dùng đúng transcript version.

### Phase 5 - GPU/lip-sync tùy chọn

Mục tiêu: thêm tính năng nâng cao mà không ảnh hưởng pipeline mặc định.

- Queue/container/image riêng cho GPU.
- Kiểm tra consent/policy flag trước khi chạy voice cloning/lip-sync.
- Model registry, checksum, version, GPU memory estimate và deterministic settings khi có thể.
- Chunk/frame pipeline, checkpoint và resume cho video dài.
- Artifact provenance và nhãn/watermark AI theo chính sách sản phẩm.
- So sánh A/B chất lượng, thời gian và chi phí; fallback về timing sync khi model thất bại.

**Hoàn thành khi:** job GPU bị cô lập, không làm nghẽn render thường, có provenance/consent đầy đủ và failure không làm mất output timing-sync đã có.

### Phase 6 - Scale và production hardening

Mục tiêu: worker vận hành ổn định, quan sát được và tối ưu chi phí.

- Tách queue/pool CPU, AI API, GPU và render; prefetch/concurrency theo loại task.
- Heartbeat, cooperative cancel, provider timeout và shutdown không nhận task mới.
- OpenTelemetry xuyên RabbitMQ; metrics stage latency, failure, retry, provider usage, GPU/RAM/disk.
- Autoscaling theo queue depth/oldest message age/GPU utilization.
- Security scan image/dependency, SBOM, model provenance và secret rotation.
- Chaos/load test: broker restart, provider 429/5xx, worker kill giữa render, duplicate/out-of-order command.
- Benchmark chất lượng/chi phí theo ngôn ngữ, duration và provider.

**Hoàn thành khi:** rolling deploy không mất task, duplicate không tạo charge/output lần hai, có dashboard/alert/runbook và benchmark dùng để chọn capacity.

## 13. Retry, idempotency và cancel

- `toolqueue` quyết định có retry hay không; `toolai` phân loại lỗi chính xác và dừng sau một attempt.
- Worker có thể retry ngắn cho thao tác nội bộ an toàn như reconnect/upload part, nhưng không tự lặp vô hạn API tính phí.
- Idempotency key logic: `jobId + stage + attempt + inputChecksum + configVersion`.
- Output nằm trong prefix attempt; event completed trỏ vào immutable manifest.
- Cancel flag được kiểm tra giữa chunk/segment và gửi signal mềm cho FFmpeg trước khi buộc dừng.
- Với command trùng đang chạy, không tạo process/model inference thứ hai.
- Publisher confirm thành công rồi mới ack command; nếu crash ở ranh giới này, consumer phải deduplicate khi nhận lại.

## 14. Security và quyền riêng tư

- Không chấp nhận arbitrary URL, local path, FFmpeg option hoặc shell fragment từ message.
- Object key phải đúng prefix của workspace/project/job và được normalize/validate.
- Storage credential có quyền tối thiểu; signed URL có TTL ngắn nếu buộc phải dùng.
- Không log transcript, filename, voice sample hoặc frame người dùng nếu không cần.
- File tạm được xóa theo lifecycle; crash janitor có TTL và audit.
- Giới hạn input chống media bomb: duration, streams, resolution, FPS, sample rate, file size và decode resources.
- Voice clone/lip-sync phải có consent reference và policy approval trong command đã ký/xác thực.
- Provider bên ngoài phải được công khai trong chính sách dữ liệu và cấu hình retention phù hợp.

## 15. Testing tối thiểu

- Unit: schema, path validation, state/error mapping, FFmpeg args, timing alignment, subtitle generator.
- Integration: RabbitMQ + MinIO/S3 bằng Testcontainers, FFmpeg chạy với fixture thật.
- Contract: command/event JSON schema tương thích với `toolqueue`.
- Golden media: so sánh metadata/timeline/stream structure; không chỉ so byte video encode.
- Failure: corrupted media, provider timeout/429, disk full, kill process, cancel, duplicate command, upload fail.
- Performance: realtime factor cho STT/render, peak RAM/GPU, temp disk và video dài.

## 16. Definition of Done chung

- Stage implement interface chung, validate input và trả artifact manifest chuẩn.
- Có unit/integration test cho happy path và failure path quan trọng.
- Retry/cancel/duplicate không tạo output hoặc provider charge ngoài ý muốn.
- File tạm được cleanup, resource/process/GPU memory được giải phóng.
- Log/metric/trace có `correlationId`, `jobId`, `stage`, `attempt` nhưng không có secret/PII không cần thiết.
- Event chỉ completed sau khi output đọc lại được và QC pass.
- Provider/model/FFmpeg version, input checksum và config version được lưu để tái hiện kết quả.
- Contract, `.env.example`, Dockerfile và tài liệu vận hành được cập nhật cùng code.

## 17. Việc chưa nên làm ở MVP

- Không chạy toàn pipeline trong một HTTP request.
- Không dùng FastAPI BackgroundTasks cho STT/render.
- Không thêm nhiều STT/TTS provider cùng lúc; làm một provider đạt chuẩn trước.
- Không tải model GPU trong mỗi message; model phải được warm/reuse theo worker process.
- Không ghi thẳng bảng của `tool` hoặc tự quyết định stage tiếp theo.
- Không render lại toàn video khi chỉ một segment voice/subtitle thay đổi nếu artifact downstream có thể reuse.
- Không cam kết lip-sync hoàn hảo hoặc bật voice cloning mặc định.

