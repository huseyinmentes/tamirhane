# syntax=docker/dockerfile:1
#
# Tamirhane'nin arayüzü ve orkestratörü.
# Ajanların kum havuzları bu imajın içinde koşmaz: her test ve komut, Docker'ın
# bu konteynerin yanında açtığı ağsız, yetkisiz ayrı bir konteynerde çalışır (compose.yaml).

FROM docker:29-cli AS docker-cli

# Tam imaj bilerek seçildi: git içinde hazır gelir, paket kurma adımı gerekmez.
FROM python:3.13

COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker

COPY pyproject.toml requirements.lock /src/
COPY tamirhane /src/tamirhane
# Sürümler kilitlidir (requirements.lock): bugün kurulan imaj, testlerin koştuğu sürümlerle gelir.
# Kurumsal bir vekil sunucunun kök sertifikası gerekiyorsa derlerken verilir, imaja yazılmaz:
#   docker build --secret id=ca_bundle,src=/yol/kok-sertifika.crt .
RUN --mount=type=secret,id=ca_bundle,required=false \
    if [ -s /run/secrets/ca_bundle ]; then export PIP_CERT=/run/secrets/ca_bundle; fi; \
    pip install --no-cache-dir --disable-pip-version-check --require-hashes -r /src/requirements.lock \
    && pip install --no-cache-dir --disable-pip-version-check --no-deps /src \
    && rm -rf /src \
    && ln -s "$(python -c 'import claude_agent_sdk, pathlib; print(pathlib.Path(claude_agent_sdk.__file__).parent / "_bundled" / "claude")')" /usr/local/bin/claude

# Claude Code modele hangi klasörde çalıştığını söyler; kum havuzundaki adla aynı olsun diye boş bir /work durur.
RUN mkdir /work

# data/depolar/ altındaki kopyalar bilgisayarınızdaki kullanıcınındır; git başka bir kullanıcının deposunu yoksa okumaz.
RUN git config --system --add safe.directory '*'

WORKDIR /app
# Görevler, sınav sonuçları ve kayıtlar. compose.yaml bu klasörün üstüne depodaki data/ klasörünü bağlar.
COPY data ./data

ENV TAMIRHANE_HOME=/data \
    PYTHONUNBUFFERED=1
EXPOSE 8321
ENTRYPOINT ["tamirhane"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8321"]
