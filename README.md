# X-Odonto

X-Odonto e um gestor local de imagens odontologicas por paciente.

O objetivo do app e manter uma estrutura de arquivos simples e previsivel, sem exigir que o
usuario escolha pastas manualmente no uso diario.

## Estrutura de dados

Por padrao, o app cria uma pasta local de dados com esta organizacao:

```text
x_odonto_dados/
  pacientes/
  backups/
  config.json
  x_odonto.sqlite
```

O SQLite funciona como indice local. A estrutura de pastas continua legivel fora do app, mas
o banco permite busca rapida de pacientes e imagens.

O local de armazenamento pode ser trocado pela interface em `Trocar pasta`. O app guarda
essa preferencia e volta a abrir na pasta escolhida.

Locais padrao:

```text
macOS:   ~/Library/Application Support/X-Odonto/x_odonto_dados
Windows: %LOCALAPPDATA%\X-Odonto\x_odonto_dados
Linux:   ~/.local/share/X-Odonto/x_odonto_dados
```

Modelo inicial:

```text
patients
  id
  name
  slug
  created_at
  updated_at

images
  id
  patient_id
  category        # tipo do exame
  modality        # detalhe interno legado, preenchido como geral
  region          # detalhe interno legado, preenchido como geral
  local
  exam_date
  file_path
  original_path
  created_at
  updated_at
```

As imagens dos pacientes serao organizadas em subpastas como:

```text
pacientes/
  ari_andrade_do_nascimento/
    rx/
      periapical/
        total/
          2025-03-10.jpg
```

Quando houver conflito de nome, o app preserva o arquivo existente e gera sufixos:

```text
2025-03-10.jpg
2025-03-10_2.jpg
```

## Desenvolvimento

Crie um ambiente virtual:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

Execute o app:

```bash
x-odonto
```

Ou:

```bash
python -m x_odonto
```

## Fluxo MVP

O app ja permite:

- criar paciente pelo nome;
- buscar pacientes;
- selecionar um paciente;
- adicionar imagem ou PDF;
- informar tipo, local e data;
- copiar o arquivo para a estrutura oficial;
- listar imagens cadastradas do paciente;
- filtrar imagens por tipo;
- mostrar preview basico quando o arquivo for uma imagem suportada pelo Qt;
- ampliar imagem em uma janela maior;
- excluir imagem com confirmacao.
- organizar uma pasta existente com revisao antes de copiar.

## Organizador De Pasta Existente

Em `Arquivo > Organizar pasta existente...`, o app varre imagens/PDFs de forma recursiva,
sugere paciente, tipo, local e data pelo nome/caminho, e mostra uma tabela de revisao.

O organizador copia os arquivos para o armazenamento do X-Odonto e registra no SQLite.
Ele nao move nem apaga os arquivos originais.

## Integracao OdontoRX

O X-Odonto inclui um fluxo interno para preparar radiografias:

- selecionar uma imagem ja cadastrada no paciente;
- preencher data, dente(s) e tipo do registro;
- marcar corte no preview;
- adicionar cabecalho automaticamente;
- substituir o registro selecionado pelo JPEG final na pasta correta do paciente.

Tipos de exame:

```text
RX Periapical
RX Panoramico
Tomografia
Foto
Laudo
```

O campo `Local` nao entra no caminho da pasta. Ele fica apenas no banco e na tela.
Para `RX Periapical`, o Local e obrigatorio; para os outros tipos, e opcional.

## Dependencias principais

- PySide6 para a interface desktop.
- Pillow para manipulacao de imagens.
- PyMuPDF para leitura/conversao de PDFs.
- OpenCV para processamento de imagem.
