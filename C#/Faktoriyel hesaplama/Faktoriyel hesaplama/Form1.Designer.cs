namespace Faktoriyel_hesaplama
{
    partial class Form1
    {
        /// <summary>
        ///  Required designer variable.
        /// </summary>
        private System.ComponentModel.IContainer components = null;

        /// <summary>
        ///  Clean up any resources being used.
        /// </summary>
        /// <param name="disposing">true if managed resources should be disposed; otherwise, false.</param>
        protected override void Dispose(bool disposing)
        {
            if (disposing && (components != null))
            {
                components.Dispose();
            }
            base.Dispose(disposing);
        }

        #region Windows Form Designer generated code

        /// <summary>
        ///  Required method for Designer support - do not modify
        ///  the contents of this method with the code editor.
        /// </summary>
        private void InitializeComponent()
        {
            btn1 = new Button();
            lbl1 = new Label();
            tb1 = new TextBox();
            SuspendLayout();
            // 
            // btn1
            // 
            btn1.Location = new Point(484, 458);
            btn1.Name = "btn1";
            btn1.Size = new Size(239, 34);
            btn1.TabIndex = 0;
            btn1.Text = "faktöriyel hesapla";
            btn1.UseVisualStyleBackColor = true;
            btn1.Click += btn1_Click;
            // 
            // lbl1
            // 
            lbl1.AutoSize = true;
            lbl1.Location = new Point(576, 535);
            lbl1.Name = "lbl1";
            lbl1.Size = new Size(72, 25);
            lbl1.TabIndex = 1;
            lbl1.Text = "SONUÇ";
            // 
            // tb1
            // 
            tb1.Location = new Point(484, 386);
            tb1.Name = "tb1";
            tb1.Size = new Size(239, 31);
            tb1.TabIndex = 2;
            // 
            // Form1
            // 
            AutoScaleDimensions = new SizeF(10F, 25F);
            AutoScaleMode = AutoScaleMode.Font;
            ClientSize = new Size(1335, 916);
            Controls.Add(tb1);
            Controls.Add(lbl1);
            Controls.Add(btn1);
            Name = "Form1";
            Text = "Faktoriyel";
            ResumeLayout(false);
            PerformLayout();
        }

        #endregion

        private Button btn1;
        private Label lbl1;
        private TextBox tb1;
    }
}
